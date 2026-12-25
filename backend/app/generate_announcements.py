"""Generate offline route audio with the free AI4Bharat Indic Parler-TTS model.

Run this in a separate GPU-capable Python environment after accepting model access.
It deliberately does not load torch in the API process.
"""
import argparse
import hashlib
import json
import math
import os
import uuid
import wave
from array import array
from pathlib import Path
from .announcement_audio import (LANGUAGES, SPEAKERS, announcement_text,
                                 asset_metadata, audio_key, fingerprint)


def route_manifest(code,route_id):
    from .db import scope
    with scope(code) as conn:
        version=conn.execute('''SELECT v.id FROM route_versions v JOIN routes r ON r.id=v.route_id
            WHERE r.id=%s AND r.status='active' AND v.active''',(route_id,)).fetchone()
        if not version: raise ValueError('Active route not found')
        rows=conn.execute('''SELECT DISTINCT ON (stop_id) stop_id AS id,name,name_hi,name_mr,name_gu
            FROM route_stops WHERE route_version_id=%s ORDER BY stop_id,direction,sequence''',(version['id'],)).fetchall()
    return {'version_id':str(version['id']),'up':[{**row,'id':str(row['id'])} for row in rows],'down':[]}


def generate_route(code, route_id, synthesize, languages=LANGUAGES):
    """Generate from the current database snapshot when run inside the app network."""
    return generate_manifest(code,route_manifest(code,route_id),synthesize,languages)


def generate_manifest(code,manifest,synthesize,languages=LANGUAGES):
    """Generate from a device route manifest on a GPU host with no DB connection."""
    version_id=uuid.UUID(str(manifest['version_id']))
    rows=list({str(stop['id']):stop for direction in ('up','down') for stop in manifest.get(direction,[])}.values())
    generated=0
    for stop in rows:
        for language in languages:
            if language not in LANGUAGES: raise ValueError('Unsupported language')
            if asset_metadata(code,version_id,stop,language): continue
            text=announcement_text(stop,language)
            speaker=SPEAKERS[language]
            samples,rate=synthesize(text,speaker)
            if rate<8000 or len(samples)<rate//5:
                raise ValueError(f'Generated audio too short for {stop["id"]} {language}')
            peak=max(abs(float(sample)) for sample in samples)
            rms=math.sqrt(sum(float(sample)**2 for sample in samples)/len(samples))
            if rms<0.001:
                raise ValueError(f'Generated audio is silent for {stop["id"]} {language}')
            gain=min(0.1/rms,0.9/peak)
            base=audio_key(code,version_id,stop['id'],language)
            base.parent.mkdir(parents=True,exist_ok=True)
            # Atomic writes prevent a partially generated file from appearing in a manifest.
            temporary=base.with_name(base.name+'.'+uuid.uuid4().hex+'.tmp.wav')
            try:
                pcm=array('h',(round(max(-1.0,min(1.0,float(sample)*gain))*32767) for sample in samples))
                with wave.open(str(temporary),'wb') as output:
                    output.setnchannels(1);output.setsampwidth(2);output.setframerate(rate)
                    output.writeframes(pcm.tobytes())
                data=temporary.read_bytes()
                metadata={'fingerprint':fingerprint(text,speaker),'speaker':speaker,
                          'sha256':hashlib.sha256(data).hexdigest(),
                          'duration_seconds':round(len(samples)/rate,3)}
                os.replace(temporary,base.with_suffix('.wav'))
                meta_tmp=base.with_name(base.name+'.'+uuid.uuid4().hex+'.tmp.json')
                meta_tmp.write_text(json.dumps(metadata,separators=(',',':')))
                os.replace(meta_tmp,base.with_suffix('.json'))
                generated+=1
            finally:
                temporary.unlink(missing_ok=True)
    return {'version_id':str(version_id),'stops':len(rows),'generated':generated}


class IndicParler:
    def __init__(self):
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
        self.torch=torch
        self.device='cuda:0' if torch.cuda.is_available() else 'cpu'
        if self.device=='cpu':
            raise RuntimeError('GPU unavailable; refusing slow production generation on the API host')
        model_id=os.environ.get('INDIC_PARLER_MODEL_DIR','ai4bharat/indic-parler-tts')
        self.model=ParlerTTSForConditionalGeneration.from_pretrained(
            model_id, torch_dtype=torch.float16, low_cpu_mem_usage=True
        ).to(self.device)
        self.model.eval()
        self.prompt_tokenizer=AutoTokenizer.from_pretrained(model_id)
        self.description_tokenizer=AutoTokenizer.from_pretrained(self.model.config.text_encoder._name_or_path)

    def __call__(self,text,speaker):
        description=(f"{speaker}'s voice is clear and calm, with a professional transit-announcement "
                     'delivery at a moderate pace. The recording is very clear, close and has no background noise.')
        prompt=self.prompt_tokenizer(text,return_tensors='pt').to(self.device)
        style=self.description_tokenizer(description,return_tensors='pt').to(self.device)
        with self.torch.inference_mode():
            output=self.model.generate(input_ids=style.input_ids,attention_mask=style.attention_mask,
                prompt_input_ids=prompt.input_ids,prompt_attention_mask=prompt.attention_mask)
        return output.cpu().numpy().squeeze(),self.model.config.sampling_rate


def main():
    parser=argparse.ArgumentParser(description='Generate approved stop audio for an active route')
    parser.add_argument('workspace')
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--route-id',type=uuid.UUID)
    source.add_argument('--manifest',type=Path,help='Downloaded authenticated device route manifest JSON')
    parser.add_argument('--output-dir',type=Path,help='Shared work/announcement-audio directory')
    parser.add_argument('--export-manifest',action='store_true',help='Print current route snapshot as JSON without loading a speech model')
    parser.add_argument('--languages',nargs='+',choices=LANGUAGES,default=list(LANGUAGES))
    args=parser.parse_args()
    if args.export_manifest:
        if not args.route_id: parser.error('--export-manifest requires --route-id')
        print(json.dumps(route_manifest(args.workspace,args.route_id),ensure_ascii=False))
        return
    if args.output_dir: os.environ['ANNOUNCEMENT_AUDIO_DIR']=str(args.output_dir.resolve())
    engine=IndicParler()
    result=(generate_manifest(args.workspace,json.loads(args.manifest.read_text()),engine,args.languages)
            if args.manifest else generate_route(args.workspace,args.route_id,engine,args.languages))
    print(json.dumps(result))


if __name__=='__main__': main()
