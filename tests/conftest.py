import numpy as np
import pytest

from onecard import core


@pytest.fixture(autouse=True)
def no_common_vector(monkeypatch):
    """Tests use small fake vectors that share nothing, so the average complaint (a real Param 2 vector) is taken as zero."""
    monkeypatch.setattr(core, "COMMON", np.float32(0))
