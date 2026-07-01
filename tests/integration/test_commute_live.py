import pytest

import config
from services.commute import get_commute_durations


@pytest.mark.skipif(not config.GOOGLE_API_KEY, reason="需設定 GOOGLE_API_KEY")
@pytest.mark.asyncio
async def test_real_google_distance_matrix():
    result = await get_commute_durations("台北101", "台北車站", config.GOOGLE_API_KEY)
    present = [v for v in (result.walking, result.transit, result.bicycling) if v]
    assert present, "至少一種交通模式應回傳時間"
    # 回傳值應為可解析的中文時間字串，而非任意內容
    assert all(("分鐘" in v) or ("小時" in v) for v in present)
