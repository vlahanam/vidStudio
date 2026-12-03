from pydantic import ValidationError
import pytest
from app.api.schemas import Options
from app.services.security import validate_template


def test_download_option_injection_rejected():
    with pytest.raises(ValidationError): Options(quality='best; touch /tmp/pwn')
    with pytest.raises(ValidationError): Options(format='../../cookies')
    with pytest.raises(ValidationError): Options(part=0)
    with pytest.raises(ValueError): validate_template('{title}/../../{id}.{ext}')
    with pytest.raises(ValueError): validate_template('%(title)s.{ext}')
