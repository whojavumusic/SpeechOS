from mcp_host.registry import ConnectorRegistry


def test_list_connectors_returns_list():
    reg = ConnectorRegistry()
    connectors = reg.list_connectors()
    assert isinstance(connectors, list)
