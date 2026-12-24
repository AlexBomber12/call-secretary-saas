# Internal pilot profile

The SERVER interlock remains closed. This profile describes the candidate and reproducible local tests. It does not authorize connections to suppliers.

## Member

Accept the operator's invitation using the invited identity. An invitation without a personal number opens the inbox and permits connecting a personal AI before any forwarding setup. It requires the internal €0 offer. Ordinary invitations retain the original one-number claim. To add forwarding later, request an available number in the workspace, then complete both existing direct and forwarded phone challenges. A capacity refusal leaves the workspace intact.

A shared outbound line carries one authorized question at a time. It cannot receive a callback for the last user. For a reply by phone, arrange a dedicated verified route separately. Do not promise the recipient a callback path on the pooled number.

In ChatGPT, give the intended outcome and a synthetic international number. The bundled skill asks for facts that could materially change the answer and preserves existing exact permissions. A task notification wakes the originating conversation. Read the current task before quoting an answer. Missing information or a lost notification does not authorize another call. Review the private result in the workspace if a client cannot receive events.

From a message, choose **Ask a follow-up question** to open a blank draft linked to the source. Enter a destination you trust and a new question. The link does not authorize dispatch or grant access to the prior message. Deleting the source clears the link and leaves separately authored drafts intact.

Choose the report language separately from the opening language in assistant settings. A partial conversation can leave the question unresolved. A completed call means a reply was recorded. A caller's request is never proof of approval.

## Operator

1. In Invitations, explicitly select the sponsored offer and optional personal number. Use synthetic identities only. Existing customers and invitation semantics stay unchanged.
2. In Numbers, designate a pre-provisioned **lab** route as shared outbound at creation. Use only a matching synthetic DID, ingress and secret reference. This role is separate from inventory available for forwarding. A shared lease is invisible in the member's line and in the member directory.
3. Migration 025 seeds installation capacity, inbound headroom and the existing daily and monthly technical ceilings in micro-euros. Only the database operator can change this policy. At default capacity three, outbound cannot take the last permit. Occupied and unresolved slots count. A change does not terminate established calls. Zero monthly subscription never disables cost controls.
4. A closed slot and a definitive task result free the shared identity, including a message removed before the summary. If a timeout occurred before a slot existed, dispatch was impossible. The answer remains unknown and the lease can expire. An ambiguous handoff with a slot stays fenced. Never redial automatically or release a blocked slot based only on age.
5. The release selector defaults to GPT Live 1.2 with low speech eagerness and the member's voice. No additional goal checker or per-call planning request is enabled. Astra builds a short report from both sides in the owner's language. A Live duration receipt contributes to the receipt count and active_ms. Null means no duration receipt. This is separate from token counts, supplier invoices and the reserved budget. The local deterministic peer retains its original wire protocol. Product rehearsals exercise both protocol families.
6. Apply migrations 023–026 in order on fresh local fixtures. To stop a rehearsal, let its isolated project clean up. Never downgrade the database underneath active leases. Use the existing per-line SIP rollback drill independently of application rollback.

## Verification

Run the following from the repository root with the documented [lab dependencies](../LAB.md).

```sh
python3 checks/dial.py
python3 checks/plugin.py
python3 offline/compose.py shared
python3 offline/compose.py test
python3 offline/product_stack.py rehearse
python3 checks/run.py fast
python3 checks/run.py sip identity mcp browser faults limits full
```

The shared fixture checks four members, access without numbers, competing claims, history after identity reuse, 13 months of internal coverage, inbound headroom and duration receipts. Its SQL controls roll back. The dial compiler tests 3, 10, 100 and 1,000 route names with exact destination permissions. These are compiler cases, not a 1,000-route SIP deployment. Synthetic calls and stub events do not prove an external ChatGPT subscription, live telephony, supplier agreement or conversational quality.

## Carrier qualification before SERVER

Confirm the trial's automatic top-up policy, rate sheet, permitted use for delegated AI calls, geographic restrictions, CLIP rights, concurrent channels, forwarding, DTMF, NAT, cancellation and charging for rejected or unanswered calls. Verify a separate owner and a tested route back. Obtain the supplier's confirmation before using a number across accounts. Keep credentials outside Git, tool arguments, chat and journals. Use an isolated test line only after explicit authority. Do not change the existing household gateway.

See [SERVER](../SERVER.md) for the remaining live gates. Commercial subscription activation, Stripe webhooks, real callback windows, verified one-shot client intent, mixed carrier failover and a consented quality comparison remain separate work.
