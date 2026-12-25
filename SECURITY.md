# Security

## Report a problem

Please do not open a public issue for a security problem. Use **Security → Report a vulnerability** on the GitHub page of this repository. Say what you found, how to repeat it, and what someone could do with it.

Test only on your own installation. Do not test on a server or on data that belongs to someone else.

Fixes are made on the `main` branch. There are no older supported versions yet.

## How it is protected

- Each company has its own PostgreSQL database and database user.
- Passwords are hashed with Argon2. Sign-in also needs a one-time e-mail code, which expires after 10 minutes and allows 5 attempts.
- Sessions are stored as hashes, expire after 12 hours and can be ended.
- Permissions are checked on the server for every request.
- Saved SMTP passwords are encrypted with `ENCRYPTION_KEY`.
- PostgreSQL and Redis publish no ports, and the gateway listens only on this computer.

## Not done yet

There has been no independent security review or penetration test. The limit on requests per address is shared by everyone behind the gateway until trusted proxies are set up.
