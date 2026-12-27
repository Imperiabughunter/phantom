# CYBER DETECTIVE — Engineering Reference

## Purpose

CYBER DETECTIVE is PHANTOM's adversary investigation and attribution intelligence module.
It correlates security events, session data, network indicators, and callback evidence to
help investigators understand the infrastructure and behaviour behind suspicious activity.

## Attribution Model

| Level | Name | Description |
|---|---|---|
| 1 | Connection Identification | What connection was observed? |
| 2 | Network Intelligence | ASN, provider, approximate location |
| 3 | Session Correlation | Which activities appear related? |
| 4 | Infrastructure Correlation | Linked IPs, domains, ASNs |
| 5 | Corroborated Attribution | Independent, reliable identity evidence |

Human identity is never inferred from a network observation alone. Attribution Level 5
requires independent, corroborated evidence beyond IP address metadata.

## Finding Types

| Type | Meaning |
|---|---|
| `observed_fact` | Directly observed, verifiable data point |
| `inference` | Reasonable conclusion from evidence |
| `hypothesis` | Plausible explanation requiring further investigation |
| `unknown` | Insufficient evidence to form a conclusion |

## Active Device Investigation Research

The active device investigation concept is documented here as a research item.

**Objective**: Establish whether a device interaction mechanism can be implemented in a
controlled, authorised environment, and what information it can reliably return.

**Current status**: PARTIALLY IMPLEMENTED

What is built:
- Callback infrastructure receiving authenticated, uniquely identified requests.
- Callback client registration with explicit consent requirement.
- Allowed field filtering (client specifies which fields it may return).
- Timestamp recording, source IP observation, user agent capture.
- Evidence association for validated callbacks.

What is NOT implemented:
- Covert software installation on third-party devices.
- Persistence mechanisms.
- Remote command execution.
- Operating-system-level information collection from unowned devices.
- Automatic device fingerprinting beyond what a standard HTTP connection exposes.

**Authorisation requirement**: A callback client may only be registered after
`consent_confirmed: true` is explicitly submitted. This field documents that the
registering user confirms the client will only be used against systems they own or
have explicit written authorisation to test.

**What callbacks can observe** (within the allowed_fields list):
- Source IP as seen by the PHANTOM server.
- User-agent string.
- Request headers (explicitly opt-in per allowed_fields).
- TLS metadata (if available from the proxy layer).

**What callbacks cannot prove**:
- The identity of a person.
- That the source IP belongs to the attacker rather than a proxy, VPN, or shared network.
- That callback data has not been spoofed (token authentication reduces this risk but
  does not eliminate it for a determined adversary who has obtained the token).

## Relationship Graph

Relationships in the graph are stored database records created from verified evidence.
The graph does not generate hypothetical connections to populate the interface.
Every edge must have an `evidence_basis` or be marked with a confidence score and
the source of the inference.

## Confidence Scores

Separate confidence scores are maintained per dimension:
- `source_connection`: confidence in what connection was observed
- `network`: confidence in network/ASN identification
- `session`: confidence in session correlation
- `campaign`: confidence in campaign relationship
- `identity`: confidence in human identity (almost always 0.0)
