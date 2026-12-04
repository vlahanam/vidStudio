from typing import Literal
from pydantic import BaseModel, Field, field_validator
from app.config import config
from app.services.security import classify_url


class URLRequest(BaseModel):
    url: str = Field(max_length=2048)

    @field_validator('url')
    @classmethod
    def validate(cls, v):
        return classify_url(v.strip())[2]


class Filters(BaseModel):
    max_count: int = Field(100, ge=1, le=500)
    date_from: str | None = Field(None, pattern=r'^\d{4}-\d{2}-\d{2}$')
    date_to: str | None = Field(None, pattern=r'^\d{4}-\d{2}-\d{2}$')
    min_duration: int = Field(0, ge=0)
    max_duration: int | None = Field(None, ge=1)
    min_views: int = Field(0, ge=0)


class ScanRequest(URLRequest):
    filters: Filters = Field(default_factory=Filters)
    page: int = Field(1, ge=1, le=1000)
    page_size: int = Field(25, ge=1, le=100)
    tab: Literal['videos', 'shorts', 'streams'] = 'videos'


class Options(BaseModel):
    quality: Literal['best', '2160', '1440', '1080', '720', '480', '360'] = 'best'
    format: Literal['mp4', 'mkv', 'mp3', 'm4a'] = 'mp4'
    subtitles: bool = False
    transcript: bool = True
    thumbnail: bool = True
    skip_downloaded: bool = True
    zip: bool = False
    part: Literal['all'] | int = 1

    @field_validator('part')
    @classmethod
    def valid_part(cls, v):
        if isinstance(v, int) and not 1 <= v <= 1000: raise ValueError('Invalid part')
        return v


class JobRequest(BaseModel):
    name: str = Field('Video download', min_length=1, max_length=160)
    urls: list[str] = Field(default_factory=list, max_length=config.max_batch)
    items: list[URLRequest] = Field(default_factory=list, max_length=config.max_batch)
    channel: ScanRequest | None = None
    options: Options = Field(default_factory=Options)
