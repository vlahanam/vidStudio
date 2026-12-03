from pathlib import Path
from pydantic import BaseModel, Field, field_validator
from urllib.parse import urlsplit
from app.config import config
from app.models import Session, Setting
from app.services.security import contained, validate_template


class Settings(BaseModel):
    download_dir: str = 'downloads'
    concurrency: int = Field(3, ge=1, le=config.worker_pool_size)
    rate_limit_kbps: int = Field(0, ge=0, le=1000000)
    proxy: str = ''
    retention_days: int = Field(30, ge=1, le=3650)
    max_file_mb: int = Field(2048, ge=1, le=50000)
    max_duration: int = Field(14400, ge=1, le=604800)
    filename_template: str = '{platform}/{uploader}/{upload_date}_{title}_{id}.{ext}'

    @field_validator('download_dir')
    @classmethod
    def directory(cls, v):
        if not v or Path(v).is_absolute() or '..' in Path(v).parts or v.split('/')[0] in {'cookies', 'engine', 'archive'}:
            raise ValueError('Chọn thư mục tương đối bên trong /data, ví dụ downloads')
        contained(config.data_dir, v)
        return v

    @field_validator('filename_template')
    @classmethod
    def template(cls, v):
        return validate_template(v)

    @field_validator('proxy')
    @classmethod
    def valid_proxy(cls, v):
        if v and (urlsplit(v).scheme not in {'http', 'https', 'socks5', 'socks5h'} or not urlsplit(v).hostname):
            raise ValueError('Proxy cần có dạng http://host:port hoặc socks5://host:port')
        return v


def get_settings() -> Settings:
    with Session() as db:
        row = db.get(Setting, 1)
        return Settings(**(row.value if row else {}))


def save_settings(value: Settings):
    with Session() as db:
        row = db.get(Setting, 1) or Setting(id=1)
        row.value = value.model_dump()
        db.add(row)
        db.commit()
