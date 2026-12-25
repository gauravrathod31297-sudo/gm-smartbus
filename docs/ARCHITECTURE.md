# How GM SmartBus is built

```mermaid
flowchart LR
  A[Admin in a browser] --> G[nginx gateway]
  N[Admin apps] --> G
  B[Bus phone or Linux computer] --> G
  G --> W[Next.js dashboard]
  G --> S[FastAPI server]
  S --> M[(Main database)]
  S --> C[(One database per company)]
  S --> R[(Redis)]
  R --> J[Workers: e-mail, new companies, clean-up]
  J --> M
  J --> C
  S --> O[OSRM road router]
```

## Two kinds of admin

- The **platform admin** approves companies, sets licences and publishes app versions.
- The **company admin** manages buses, drivers, routes and users of one company.

They have separate permissions and, on phones and computers, separate apps.

## Data

The main database holds companies, sign-in addresses, licences and the e-mail queue. Everything about buses, trips and people of a company is in that company's own database, with its own database user. `backend/app/migrations.py` keeps all of them on the same version.

A new company sends an application first. Its database is made by the provision worker only after the platform admin approves it.

## A trip

1. A bus device is paired once with a one-time key and gets its own token.
2. It downloads the route given to its bus, with stops and voice messages.
3. GPS points are saved on the device and sent when there is a network.
4. The device finds the direction and the next stop, and speaks before each stop.
5. The dashboard gets new positions over a WebSocket. If that fails, it asks every few seconds.

Road distance and ETA come from OSRM, using OpenStreetMap roads. If the router is not running, the dashboard shows the straight-line distance and says so. It never invents a position.
