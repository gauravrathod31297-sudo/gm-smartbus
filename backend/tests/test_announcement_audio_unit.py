import os
import tempfile
import unittest
import uuid
from unittest.mock import patch

from app.announcement_audio import announcement_text,asset_metadata,attach_audio,audio_key
from app.generate_announcements import generate_manifest


class AnnouncementAudioTest(unittest.TestCase):
    def test_four_language_generation_is_versioned_and_invalidates_edited_text(self):
        version=str(uuid.uuid4());stop_id=str(uuid.uuid4())
        stop={'id':stop_id,'name':'Central Station','name_hi':'सेंट्रल स्टेशन',
              'name_mr':'मध्यवर्ती स्थानक','name_gu':'સેન્ટ્રલ સ્ટેશન'}
        manifest={'version_id':version,'up':[stop],'down':[stop]}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'ANNOUNCEMENT_AUDIO_DIR':directory}):
            fake=lambda text,speaker:([0.1]*4800,16000)
            result=generate_manifest('client-one',manifest,fake)
            self.assertEqual(result['generated'],4)
            self.assertEqual(generate_manifest('client-one',manifest,fake)['generated'],0)
            attached=attach_audio([stop],'client-one',version,['en','hi','mr','gu'])[0]['audio']
            self.assertEqual(set(attached),{'en','hi','mr','gu'})
            self.assertTrue(attached['gu']['url'].startswith('/api/device/audio/'))
            self.assertIsNone(asset_metadata('client-two',version,stop,'gu'))
            changed={**stop,'name_gu':'નવું સ્ટેશન'}
            self.assertIsNone(asset_metadata('client-one',version,changed,'gu'))
            self.assertIn('કૃપા કરીને',announcement_text(stop,'gu'))
            with self.assertRaises(ValueError):audio_key('../client-two',version,stop_id,'gu')


if __name__=='__main__':unittest.main()
