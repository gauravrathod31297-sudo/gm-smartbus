import {copyFileSync, mkdirSync} from 'node:fs';
import {resolve} from 'node:path';

const root = resolve(import.meta.dirname, '..');
mkdirSync(resolve(root, 'public'), {recursive: true});
for (const file of ['maplibre-gl-worker.mjs', 'maplibre-gl-shared.mjs']) {
  copyFileSync(resolve(root, 'node_modules/maplibre-gl/dist', file), resolve(root, 'public', file));
}
