"""Phase 8 Opt-In Tier 2 Cloud Adapters (`VI_ALLOW_CLOUD_AI=true`, `vi-cloud-ai` `.14`)."""

from vi_automation.adapters.cloud.budget import (
    BudgetExceededError,
    EpisodeBudgetLedger,
    SpendRecord,
)
from vi_automation.adapters.cloud.elevenlabs import ElevenLabsTTSAdapter
from vi_automation.adapters.cloud.gemini import (
    GeminiDecision2QAAdapter,
    GeminiFlashTTSVoiceAdapter,
    GeminiLyria4MusicAdapter,
    GeminiNanoBanana3ImageAdapter,
    GeminiNeonScriptAdapter,
    GeminiOmniFlashMotionAdapter,
)
from vi_automation.adapters.cloud.higgsfield import (
    HiggsfieldMotionClipAdapter,
    HiggsfieldMotionClipResult,
)
from vi_automation.adapters.cloud.transport import (
    ALLOWED_CLOUD_AI_HOSTS,
    CloudJsonTransport,
    assert_allowed_cloud_url,
    require_cloud_ai_enabled,
)

__all__ = [
    "ALLOWED_CLOUD_AI_HOSTS",
    "BudgetExceededError",
    "CloudJsonTransport",
    "ElevenLabsTTSAdapter",
    "EpisodeBudgetLedger",
    "GeminiDecision2QAAdapter",
    "GeminiFlashTTSVoiceAdapter",
    "GeminiLyria4MusicAdapter",
    "GeminiNanoBanana3ImageAdapter",
    "GeminiNeonScriptAdapter",
    "GeminiOmniFlashMotionAdapter",
    "HiggsfieldMotionClipAdapter",
    "HiggsfieldMotionClipResult",
    "SpendRecord",
    "assert_allowed_cloud_url",
    "require_cloud_ai_enabled",
]
