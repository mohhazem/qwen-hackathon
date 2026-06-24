"""The 8 fixed personas, mirroring the names the frontend renders
(frontend/app/mocks/scripts.ts). Roles are NOT fixed here — assigned per game."""
from app.events.schemas import AgentInfo

ROSTER: list[AgentInfo] = [
    AgentInfo(id="aldric", name="Aldric", persona="stern logician; trusts patterns, not people"),
    AgentInfo(id="bram", name="Bram", persona="jovial storyteller; deflects with charm"),
    AgentInfo(id="casimir", name="Casimir", persona="paranoid; counts everyone's words"),
    AgentInfo(id="delphine", name="Delphine", persona="soft-spoken; dreams more than she says"),
    AgentInfo(id="edda", name="Edda", persona="blunt accuser; never retracts"),
    AgentInfo(id="felix", name="Felix", persona="nervous optimist; follows the crowd"),
    AgentInfo(id="greta", name="Greta", persona="cold strategist; speaks in odds"),
    AgentInfo(id="hollis", name="Hollis", persona="old skeptic; doubts even the moon"),
]
