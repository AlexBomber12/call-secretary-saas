# SERVER preparation, stage 1

Purpose: rehearse the packaging of the family service on a disposable Linux Docker Engine. No live installation is authorized. The existing gateway remains the only registration owner. Never attach a second gateway to its network, socket or volumes. No prior call history is imported.

Acceptance: build release binaries without sandbox features. Exercise a clean empty database, separate receipt store, least privilege, locked application startup, web availability and an unregistered Asterisk. Keep the lab stack unchanged. Test isolation failures before starting containers. No inbound host ports, external networks, real secrets, paid requests, domain changes or deployment actions. An offline pass does not close L01.

Rollback: discard only the disposable project. No production state changes are part of this stage.
