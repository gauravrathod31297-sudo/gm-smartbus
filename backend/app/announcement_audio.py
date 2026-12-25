"""Versioned, tenant-isolated audio assets for pre-arrival stop announcements."""
import hashlib
import json
import os
import uuid
from pathlib import Path

LANGUAGES = ('en', 'hi', 'mr', 'gu')
FIELDS = {'en': 'name', 'hi': 'name_hi', 'mr': 'name_mr', 'gu': 'name_gu'}
TEMPLATES = {
    'en': 'Next stop: {name}. Please prepare to alight.',
    'hi': 'अगला स्टॉप: {name}। कृपया उतरने के लिए तैयार रहें।',
    'mr': 'पुढील थांबा: {name}. कृपया उतरण्यासाठी तयार राहा.',
    'gu': 'આગળનું સ્ટોપ: {name}. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.',
}
SPEAKERS = {'en': 'Mary', 'hi': 'Divya', 'mr': 'Sunita', 'gu': 'Neha'}
MODEL = 'ai4bharat/indic-parler-tts'
AUDIO_PIPELINE_VERSION = 'pcm16-rms-v2'


def announcement_text(stop, language):
    if language not in LANGUAGES:
        raise ValueError('Unsupported announcement language')
    name = (stop.get(FIELDS[language]) or stop['name']).strip().lstrip('-–—• ')
    return TEMPLATES[language].format(name=name)


def audio_key(code, version_id, stop_id, language):
    if language not in LANGUAGES:
        raise ValueError('Unsupported announcement language')
    if not code or any(character not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for character in code):
        raise ValueError('Invalid workspace code')
    root=os.environ.get('ANNOUNCEMENT_AUDIO_DIR')
    if not root:
        from .config import settings
        root=settings().announcement_audio_dir
    return Path(root) / code / str(uuid.UUID(str(version_id))) / str(uuid.UUID(str(stop_id))) / language


def fingerprint(text, speaker):
    return hashlib.sha256(json.dumps([MODEL, AUDIO_PIPELINE_VERSION, speaker, text], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def asset_metadata(code, version_id, stop, language):
    """Expose only a complete asset matching the current route snapshot and text."""
    base = audio_key(code, version_id, stop['id'], language)
    try:
        metadata = json.loads(base.with_suffix('.json').read_text())
        if metadata['speaker'] != SPEAKERS[language]:
            return None
        if metadata['fingerprint'] != fingerprint(announcement_text(stop, language), metadata['speaker']):
            return None
        path = base.with_suffix('.wav')
        if not path.is_file() or path.stat().st_size < 44:
            return None
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if checksum != metadata['sha256']:
            return None
        return {'url': f'/api/device/audio/{version_id}/{stop["id"]}/{language}',
                'sha256': checksum, 'duration_seconds': metadata['duration_seconds'],
                'content_type': 'audio/wav'}
    except (OSError, KeyError, ValueError, TypeError):
        return None


def attach_audio(rows, code, version_id, languages):
    return [{**stop, 'audio': {language: item for language in languages
            if language in LANGUAGES and (item := asset_metadata(code, version_id, stop, language))}}
            for stop in rows]
