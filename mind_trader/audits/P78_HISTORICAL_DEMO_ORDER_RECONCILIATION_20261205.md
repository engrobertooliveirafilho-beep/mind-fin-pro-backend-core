# P78 historical DEMO order reconciliation — 2026-12-05

## Finding

A P78 DEMO order was sent on 2026-06-12. The Drive record `p78_report.json` (ID `1Pb60Gd9gloBhgbVBbQ9YSKL172Xr6t9z`) records account `108130848`, server `MetaQuotes-Demo`, EURUSD, 0.01 lot, `ORDER_CHECK_RETCODE=0`, `ORDER_SEND_RETCODE=10009`, and `ORDER_SENT=true`. Its timestamp is `2026-06-12T15:59:40.214153Z`.

A P79 monitor snapshot about two minutes later (`p79_report.json`, ID `1PbOSsHlQv5ARk_LYFdRVrghn9pf6eXiQ`; `p79_positions.json`, ID `1fjrd3m4IA3dveSOpaHG7A_pyWOyASPqC`) records one EURUSD position, ticket `9067545337`, volume 0.01, magic `780078`, and comment `MIND_P78_DEMO_ON`. The P78 send report does not contain the ticket, so the monitor snapshot is corroborating evidence rather than an order-ID join.

The P75 controlled audit (Drive ID `1ruuur5qlbKlx4fh1EwLwFgEBgyBi7bqJ`) is a different run and says `sent_to_mt5_demo=false`, `execution_armed=false`, and `manual_confirmation=false`. It was blocked by its control gates.

## Scope boundary

This confirms the historical P78 DEMO send. It does not prove that P2827 consumed `P2827_LIVE_TEST_0002` or generated a new order: the P2827 dossier (Drive ID `1NGGCx4d23HfUn9S1-cvAP-EdS-n-ef4t`) still reports the causal chain as unproven. Keep P78 and P2827 as separate runs.

## Git reconciliation and correction

At the inspected `main` HEAD `3686a683ab9222da83a3c1861fe159ae3cb4fdd3`, both the canonical P78 entrypoint and its product mirror imported MetaTrader5 and contained an executable `mt5.order_send(request)`. The isolated ET665 audit branch already documented a fail-closed correction, but the inspected `main` still had the executable copies.

This branch replaces both copies with the offline blocked-report behavior and adds focused AST/runtime regressions. Historical evidence is preserved above; the change does not reconnect MT5 or send an order.

## Validation

Focused offline candidate checks: 2/2 PASS (no MT5 import/order calls; both entrypoints return `ORDER_SENT=false` and write blocked reports). This is scoped validation of the proposed P78 correction; it is not a full repository suite or a new DEMO execution.

## Source records

- `p78_report.json` — Drive ID `1Pb60Gd9gloBhgbVBbQ9YSKL172Xr6t9z`
- `p78_order_request.json` — Drive ID `1u21U53aSRxsR3JMsZXlMVeNynlznFDLi`
- `p79_report.json` — Drive ID `1PbOSsHlQv5ARk_LYFdRVrghn9pf6eXiQ`
- `p79_positions.json` — Drive ID `1fjrd3m4IA3dveSOpaHG7A_pyWOyASPqC`
- `p75_controlled_execution_audit.json` — Drive ID `1ruuur5qlbKlx4fh1EwLwFgEBgyBi7bqJ`
- `P2827 project dossier` — Drive ID `1NGGCx4d23HfUn9S1-cvAP-EdS-n-ef4t`
