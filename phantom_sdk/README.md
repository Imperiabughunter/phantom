# PHANTOM Python SDK

Official Python SDK for the PHANTOM cyber deception platform.

## Installation

```bash
pip install phantom-sdk
# or from local source:
pip install -e phantom_sdk/
```

## Quick Start

```python
from phantom_sdk import PhantomClient

client = PhantomClient(
    api_key="phx_your_key_here",
    base_url="http://localhost:8000",
    org_id="your-org-id",
)

# Submit a security event
event = client.events.create({
    "event_type": "authentication_failure",
    "source_ip": "203.0.113.42",
    "severity": "high",
    "request_metadata": {"endpoint": "/admin"},
})
print(event["id"], event["risk_score"])

# List incidents
result = client.incidents.list(status="open")
for inc in result["items"]:
    print(inc["title"], inc["severity"])

# Enrich an indicator
result = client.trace.lookup("ip", "203.0.113.42")
print(result["enrichment"]["country_name"])

# Generate an intelligence report
report = client.intelligence.generate_report(
    "incident_summary",
    incident_id=inc["id"],
)
print(report["executive_summary"])
```

## Resources

| Resource | Description |
|---|---|
| `client.events` | Submit and query security events |
| `client.incidents` | Manage incidents |
| `client.ghost` | Decoy profiles and environments |
| `client.parallel` | File submission and analysis |
| `client.detective` | Investigations and callbacks |
| `client.trace` | Indicator enrichment |
| `client.vault` | Evidence preservation |
| `client.intelligence` | Report generation |
| `client.response` | Defensive actions |

## Running Tests

```bash
pip install respx pytest
pytest phantom_sdk/tests/
```
