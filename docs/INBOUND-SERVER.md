# Private inbound pilot

See [continuous incoming calls](CONTINUOUS.md) for the optional persistent registration, provider-managed spending and Telegram v1 upgrade. The original profiles below remain available.

T04, T06, T16, T17. The existing registration-only deployment must keep refusing calls.
Only the dedicated inbound overlay may accept a receive command for the pinned active
assignment. No implicit owner, dial path or user-selected upstream. Telegram is off by default.
See [private notification and model services](SERVER-DELIVERY.md) for the opt-in overlays.
Check the revision before admission. Rolling back must close admission first, preserve
the current conversation, withdraw registration and retain the inbox across restarts.
A restarted gateway must never replay a pending start. Verify both the registrar and
the user-visible result independently. No production changes in this exercise.

Before provider use require an internal, disposable release rehearsal, a synthetic
caller and a separate explicit two-conversation budget. No model key in the application,
PBX, image, logs or test data. A lost provider receipt is not a reason to redial.
No real carrier, DNS changes or mobile forwarding are part of this test.

## Operator path

Use the administrator session at Administration → Asterisk → Manage the dedicated line.
The line page has separate confirmation and cancellation controls. In the opt-in profile
the start action is **receive**. The registration-only profile continues to use **start**.
Both profiles use **rollback**. See [operator OpenAPI 1.4](../deploy/server/runtime/openapi.yaml).
The application checks the operator session, origin, CSRF header and revision. If a
confirmation becomes stale, reload state. Never retry a start blindly.

The dedicated gateway runs one pre-provisioned line. A registered status describes local
SIP state. It cannot certify carrier reachability or the provider's account balance.
Withdrawal fences new admissions at database commit. The controller waits up to 260 s
for no channels and no calls, requests expiry zero and checks the local registration
before stopping the PBX. The harness independently requires the matching registrar
receipt. If withdrawal is uncertain, keep the line disabled and reconcile with the
registrar. Do not start a second registration owner. The original controller profile requires a new
explicit command after a restart. In the persistent profile only the previously
confirmed, still enabled assignment can reconnect automatically. No database or inbox rollback.

## Repeat offline

From a clean source archive on a dedicated Linux Docker Engine with Compose and
Python 3.12+, run the following in the repository root. Builds fetch dependencies.
Never supply production configuration or point the exercise at an existing project.

```sh
python3 -B checks/test_inbound_server.py
python3 -B checks/pilot_runtime.py --inbound
python3 -B checks/pilot_runtime.py --site
```

The first release exercise creates an empty database, applies the additive
[inbound migration](../deploy/server/runtime/inbound.sql) while off and uses the
runtime base, site and inbound manifests with two test overlays. The last exercise
checks the original registration-only site. No test creates public listeners.
The test grants a synthetic subscriber a verified assignment directly. This checks
an existing subscriber, not live verification or mobile forwarding. The operator is
a different account. Browser sign-in uses a synthetic email challenge. The handset
sends synthesized Italian speech over RTP to the registered extension in the isolated
Asterisk namespace. An intentionally stale signed request is attempted while idle.
The negative media and authorization tests must not start any provider work.
The local model double only checks speech activity, scripted turns, delegation refusal
and receipt handling. Its words and timing cannot measure real model quality.

## Provisioning boundary

The overlay requires a read-only secret named inbound, JSON with exactly four fields.
The fields are the pinned assignment UUID, exact Italian DID, provisioned ingress
and a positive per-call hold in micro-euros. For a synthetic example only:

```json
{"assignment":"00000000-0000-4000-8000-000000000001","did":"+390600001","ingress":"line1","hold_micro_eur":90000}
```

Supply the same immutable file to API, voice and PBX. Reassignment requires withdrawal
and explicit reprovisioning. The hold is an internal reservation, not the OpenAI bill.
The release claims summary jobs only for calls admitted under that assignment. Closed
slots keep conservative holds pending reconciliation. In the base profile no Telegram, dialing or automatic
resend is enabled. The site does not contain a provider key. Voice can reach the live
socket only. API can reach the report socket only. The supervisor must provide a
separate relay process with the private live_ipc and report_ipc volumes mounted at /live and
/report. The relay is outside the application networks. Without
it, receiving is unavailable. The deployed public nginx rule allowing only GET on
admin/pilot remains untouched. Do not install the rehearsal on a live host.

## Explicitly funded WSL run

The private harness accepts --approved-inbound-6 only for a separately authorized
pair, with the dedicated project credential on standard input. CI never uses that flag.
It creates a single-use claim under /var/lib/cs-wsl-lab/server-incoming-two-6 before
any paid connection. The real relay image (inboundrelay) has no synthetic adapter.
Only this process has external networking. It accepts a maximum of two GPT Live 1.2
sessions, 55 s elapsed each, at most 50 s of input, and two gpt-6.3-astra reports
of up to 1,200 output tokens each. The 45 s handset deadline is shorter. Live speech
eagerness is low. Client delegation can only decline a request. No audio is archived.
A missing receipt, rejected request or timeout consumes its attempt. No budget is
transferred across runs. Verify billed amounts separately in provider usage.

This two-session pilot is deliberately bounded. It is not a continuous production
model service. Public routing, upstream NAT, actual SIP headers, forwarding and
a sustained quota and settlement policy need separate qualification.
