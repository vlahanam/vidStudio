from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    data_dir: Path = Path('/data')
    redis_url: str = 'redis://redis:6379/0'
    database_url: str = 'sqlite:////data/studio.db'
    api_token: str = ''
    max_batch: int = 500
    rate_limit: int = 120
    worker_pool_size: int = 16
    model_config = SettingsConfigDict(env_file=None, extra='ignore')


config = Config()
config.data_dir.mkdir(parents=True, exist_ok=True)
