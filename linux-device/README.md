# Linux bus agent

A small service for an Ubuntu or Debian computer on the bus. It reads GPS, finds the direction and the next stop, plays announcements and sends positions to the server.

Install the package from the Deployment page of your own dashboard, then pair it with the one-time key from Fleet, Devices:

```bash
sudo gm-smartbus-pair
```

The service starts by itself after pairing and after every restart. A trip ends after the bus has stood at the last stop for three minutes; driving back starts the return trip.

Stops alone do not describe the road between them. Where the road bends or two routes share a road, add stops in between, and drive the route once before you rely on it.

```bash
python3 -m unittest discover -s tests
```
