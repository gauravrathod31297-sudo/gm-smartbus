# Free satellite pictures

These two scripts make a satellite layer from Copernicus Sentinel-2 pictures. The pictures are free to use, also in a business, if the credit stays on the map. One dot is 10 metres: towns, main roads and fields are clear, single houses and bus stops are not.

The list in `fetch.py` covers 22.5 to 24.4 north and 70 to 71 east. For another area choose other pictures at <https://earth-search.aws.element84.com/v1> (collection `sentinel-2-c1-l2a`), and change `ITEMS` in `fetch.py`. In `tiles.py` change the borders, and the middle meridian (69 for UTM zone 42) if the zone is another one.

```bash
python3 infra/satellite/fetch.py          # 592 MB, checked against the published SHA-256
python3 infra/satellite/tiles.py          # needs numpy and Pillow, writes 45 MB
mkdir -p work/satellite && cp -r infra/satellite/tiles/. work/satellite/
```

Then set these in `.env` and build the dashboard again:

```
NEXT_PUBLIC_SATELLITE_TILE_URL=/satellite/{z}/{x}/{y}.webp
NEXT_PUBLIC_SATELLITE_ATTRIBUTION=Contains modified Copernicus Sentinel data 2025
NEXT_PUBLIC_SATELLITE_MAX_ZOOM=14
NEXT_PUBLIC_SATELLITE_BOUNDS=69.97,22.51,71.07,24.41
```

New pictures are seen after a restart of `web`.
