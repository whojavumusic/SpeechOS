"""Multi-process pipeline main entry point for SpeechOS.

This is an experimental implementation of the multi-process pipeline architecture.
Run with: python main_multiprocessing.py

The pipeline consists of:
- Audio Process: Wake word detection and audio capture
- STT Process: Speech-to-text transcription
- Brain Process: Intent routing and LLM planning
- TTS Process: Text-to-speech synthesis and playback

Uses the pipeline package for proper process management, watchdog restart,
and full bidirectional communication between processes.
"""

import os
import sys
import time
from typing import Optional

from pipeline import PipelineManager, PipelineMessage, MessageType, create_pipeline_manager
from pipeline.config import ensure_config_exists


def audio_process(queues, manager):
    """Audio process: handles wake word detection and audio capture."""
    print("[Audio] Starting audio process")
    
    # Signal ready
    manager.send_message("health", PipelineMessage(
        type=MessageType.HEALTH_CHECK,
        payload={"status": "ready"},
        source="audio",
    ))
    
    try:
        from audio.capture import capture_utterance
        from audio.wake import wait_for_wake_once
        from audio.session import JarvisSession, SessionState, is_sleep_phrase, load_config
        
        session = JarvisSession()
        cfg = load_config()
        
        while True:
            # Check for shutdown
            try:
                msg = queues.get_message("health", timeout=0.1)
                if msg and msg.type == MessageType.SHUTDOWN:
                    print("[Audio] Shutdown requested")
                    break
            except:
                pass
            
            # Handle sleep/wake
            if session.state == SessionState.SLEEPING:
                if not wait_for_wake_once():
                    continue
                session.activate()
                # Send wake acknowledgment to brain
                manager.send_message("audio_to_brain", PipelineMessage(
                    type=MessageType.COMMAND,
                    payload={"text": cfg.get("wake_ack_phrase", "Yes?")},
                    source="audio",
                    correlation_id=f"wake_{time.time()}",
                ))
                continue
            
            # Capture utterance
            captured = capture_utterance()
            if captured is None:
                continue
            
            # Send audio to STT for transcription
            stt_msg = PipelineMessage(
                type=MessageType.AUDIO_PCM,
                payload={
                    "pcm_bytes": captured.pcm_bytes,
                    "sample_rate": captured.sample_rate,
                    "capture_ms": captured.capture_ms,
                },
                source="audio",
                correlation_id=f"audio_{time.time()}",
            )
            manager.send_message("audio_to_stt", stt_msg)
            
    except Exception as e:
        print(f"[Audio] Error: {e}")
        # Send error notification
        manager.send_message("health", PipelineMessage(
            type=MessageType.ERROR,
            payload={"error": str(e), "process": "audio"},
            source="audio",
        ))
    finally:
        print("[Audio] Audio process stopped")


def stt_process(queues, manager):
    """STT process: handles speech-to-text transcription."""
    print("[STT] Starting STT process")
    
    # Signal ready
    manager.send_message("health", PipelineMessage(
        type=MessageType.HEALTH_CHECK,
        payload={"status": "ready"},
        source="stt",
    ))
    
    try:
        from stt.router import transcribe_pcm, get_backend_name
        
        while True:
            # Check for shutdown
            try:
                msg = queues.get_message("health", timeout=0.1)
                if msg and msg.type == MessageType.SHUTDOWN:
                    print("[STT] Shutdown requested")
                    break
            except:
                pass
            
            # Get audio from queue
            msg = manager.get_message("audio_to_stt", timeout=0.5)
            if not msg or msg.type != MessageType.AUDIO_PCM:
                continue
            
            t_stt = time.time()
            pcm_bytes = msg.payload["pcm_bytes"]
            sample_rate = msg.payload["sample_rate"]
            
            try:
                text = transcribe_pcm(pcm_bytes, sample_rate)
                stt_ms = (time.time() - t_stt) * 1000
                backend = get_backend_name()
                
                # Send transcription to brain
                trans_msg = PipelineMessage(
                    type=MessageType.TRANSCRIPTION,
                    payload={
                        "text": text,
                        "stt_ms": stt_ms,
                        "backend": backend,
                    },
                    source="stt",
                    correlation_id=msg.correlation_id,
                )
                manager.send_message("stt_to_brain", trans_msg)
                
            except Exception as e:
                print(f"[STT] Transcription error: {e}")
                # Send error to brain
                manager.send_message("stt_to_brain", PipelineMessage(
                    type=MessageType.TRANSCRIPTION,
                    payload={"text": "", "error": str(e)},
                    source="stt",
                    correlation_id=msg.correlation_id,
                ))
                
    except Exception as e:
        print(f"[STT] Error: {e}")
        manager.send_message("health", PipelineMessage(
            type=MessageType.ERROR,
            payload={"error": str(e), "process": "stt"},
            source="stt",
        ))
    finally:
        print("[STT] STT process stopped")


def brain_process(queues, manager):
    """Brain process: handles intent routing and LLM planning."""
    print("[Brain] Starting brain process")
    
    # Signal ready
    manager.send_message("health", PipelineMessage(
        type=MessageType.HEALTH_CHECK,
        payload={"status": "ready"},
        source="brain",
    ))
    
    try:
        from intent.router import route
        from intent import parse_intent
        from actions.registry import execute_command
        from agent import run_agent_loop
        from agent.history import AgentHistory
        from audio.session import JarvisSession, is_sleep_phrase, strip_wake_prefix
        
        session = JarvisSession()
        
        while True:
            # Check for shutdown
            try:
                msg = queues.get_message("health", timeout=0.1)
                if msg and msg.type == MessageType.SHUTDOWN:
                    print("[Brain] Shutdown requested")
                    break
            except:
                pass
            
            # Check for direct commands from audio (bypass STT)
            cmd_msg = manager.get_message("audio_to_brain", timeout=0.1)
            if cmd_msg and cmd_msg.type == MessageType.COMMAND:
                text = cmd_msg.payload.get("text", "")
                if text:
                    # This is likely a wake acknowledgment or sleep command
                    if is_sleep_phrase(text):
                        manager.send_message("brain_to_tts", PipelineMessage(
                            type=MessageType.TTS_REQUEST,
                            payload={"text": "Goodbye."},
                            source="brain",
                            correlation_id=cmd_msg.correlation_id,
                        ))
                        session.deactivate()
                    else:
                        # Speak the text (wake acknowledgment)
                        manager.send_message("brain_to_tts", PipelineMessage(
                            type=MessageType.TTS_REQUEST,
                            payload={"text": text},
                            source="brain",
                            correlation_id=cmd_msg.correlation_id,
                        ))
                continue
            
            # Get transcription from STT
            msg = manager.get_message("stt_to_brain", timeout=0.5)
            if not msg or msg.type != MessageType.TRANSCRIPTION:
                continue
            
            text = msg.payload.get("text", "")
            if not text:
                continue
            
            # Process command
            t_process = time.time()
            text = strip_wake_prefix(text)
            if not text:
                continue
            
            if is_sleep_phrase(text):
                # Send sleep response
                manager.send_message("brain_to_tts", PipelineMessage(
                    type=MessageType.TTS_REQUEST,
                    payload={"text": "Goodbye."},
                    source="brain",
                    correlation_id=msg.correlation_id,
                ))
                session.deactivate()
                continue
            
            # Route and execute
            routed = route(text)
            if routed.mode == "rule":
                intent = parse_intent(text)
                execute_command(intent)
                # Send result to audio
                manager.send_message("brain_to_audio", PipelineMessage(
                    type=MessageType.RESPONSE,
                    payload={"action": intent.get("action"), "success": True},
                    source="brain",
                    correlation_id=msg.correlation_id,
                ))
            elif routed.mode == "agent":
                history = AgentHistory()
                run_agent_loop(text, history, listen_fn=lambda: "")
            else:
                # Send "didn't understand" response
                manager.send_message("brain_to_tts", PipelineMessage(
                    type=MessageType.TTS_REQUEST,
                    payload={"text": "I didn't understand the command."},
                    source="brain",
                    correlation_id=msg.correlation_id,
                ))
            
            process_ms = (time.time() - t_process) * 1000
            
            # Calculate round-trip latency from original audio capture
            round_trip_ms = (time.time() - msg.timestamp) * 1000
            print(f"[Brain] Round-trip latency: {round_trip_ms:.1f}ms (processing: {process_ms:.1f}ms)")
            
    except Exception as e:
        print(f"[Brain] Error: {e}")
        manager.send_message("health", PipelineMessage(
            type=MessageType.ERROR,
            payload={"error": str(e), "process": "brain"},
            source="brain",
        ))
    finally:
        print("[Brain] Brain process stopped")


def tts_process(queues, manager):
    """TTS process: handles text-to-speech synthesis and playback."""
    print("[TTS] Starting TTS process")
    
    # Signal ready
    manager.send_message("health", PipelineMessage(
        type=MessageType.HEALTH_CHECK,
        payload={"status": "ready"},
        source="tts",
    ))
    
    try:
        from tts import speak
        
        while True:
            # Check for shutdown
            try:
                msg = queues.get_message("health", timeout=0.1)
                if msg and msg.type == MessageType.SHUTDOWN:
                    print("[TTS] Shutdown requested")
                    break
            except:
                pass
            
            # Get TTS request from queue
            msg = manager.get_message("brain_to_tts", timeout=0.5)
            if not msg or msg.type != MessageType.TTS_REQUEST:
                continue
            
            t_tts = time.time()
            text = msg.payload.get("text", "")
            if not text:
                continue
            
            # Speak with streaming enabled
            speak(text, streaming=True)
            
            tts_ms = (time.time() - t_tts) * 1000
            
            # Calculate round-trip latency (from original audio capture)
            round_trip_ms = (time.time() - msg.timestamp) * 1000
            print(f"[TTS] Round-trip latency: {round_trip_ms:.1f}ms (TTS: {tts_ms:.1f}ms)")
            
            # Notify audio process that TTS is complete (for cooldown)
            manager.send_message("tts_to_audio", PipelineMessage(
                type=MessageType.TTS_COMPLETE,
                payload={"duration_ms": tts_ms},
                source="tts",
                correlation_id=msg.correlation_id,
            ))
            
    except Exception as e:
        print(f"[TTS] Error: {e}")
        manager.send_message("health", PipelineMessage(
            type=MessageType.ERROR,
            payload={"error": str(e), "process": "tts"},
            source="tts",
        ))
    finally:
        print("[TTS] TTS process stopped")


def main():
    """Main entry point for multi-process pipeline."""
    print("=" * 60)
    print("SpeechOS Multi-Process Pipeline (Experimental)")
    print("=" * 60)
    
    # Ensure config exists
    config_path = ensure_config_exists()
    print(f"Using config: {config_path}")
    
    # Create pipeline manager
    manager = create_pipeline_manager(process_funcs={
        "audio": lambda: audio_process(manager.queues, manager),
        "stt": lambda: stt_process(manager.queues, manager),
        "brain": lambda: brain_process(manager.queues, manager),
        "tts": lambda: tts_process(manager.queues, manager),
    })
    
    # Register all processes
    manager.register_process("audio", audio_process, args=(manager.queues, manager))
    manager.register_process("stt", stt_process, args=(manager.queues, manager))
    manager.register_process("brain", brain_process, args=(manager.queues, manager))
    manager.register_process("tts", tts_process, args=(manager.queues, manager))
    
    # Start the pipeline
    manager.start()
    
    print("Pipeline started successfully!")
    print("Round-trip latency will be calculated for each command.")
    print("Press Ctrl+C to exit.\n")
    
    # Main monitoring loop
    try:
        while manager.is_running:
            # Monitor processes and restart if needed
            if not manager.monitor():
                print("[Main] Pipeline health check failed, shutting down...")
                break
            
            # Print stats periodically
            time.sleep(10.0)
            stats = manager.get_stats()
            print(f"\n[Main] Pipeline stats (uptime: {stats['uptime_seconds']:.0f}s):")
            for name, proc_stats in stats["processes"].items():
                status = "✓" if proc_stats["is_alive"] else "✗"
                print(f"  {status} {name}: restarts={proc_stats['restart_count']}, alive={proc_stats['is_alive']}")
                
    except KeyboardInterrupt:
        print("\nShutdown requested...")
    finally:
        manager.stop()
        print("All processes stopped.")


if __name__ == "__main__":
    main()