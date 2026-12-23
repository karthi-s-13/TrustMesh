# Provider routing: what is tested

Every case below runs offline against two local stubs that play Gemini and Groq with scripted answers and made-up keys. No case contacts a real provider. The tests show what the routing code does with a given answer. They do not show that the real providers answer in that way. The live runs do, for the cases they met.

**All keys of a provider share one quota by default.** A rate limit or a used-up quota therefore does not lead to another key. The [first table](#with-one-quota-for-all-keys) has the tests for that. Most tests in the second table give every key its own quota, as if `GEMINI_KEY_SCOPES` and `GROQ_KEY_SCOPES` declared them independent, and switch the limits off. So each cause is tested by itself.

Seen live, with the recordings in [the evidence](../evidence/README.md). These runs were made before the quota gateway, when a rate limit still led to the next key:

- **Key rotation: once**, in run `20261217-040513-f6814f`. `GEMINI_API_KEY` got a 429, and the next request succeeded. That version did not log which key succeeded, so the log alone does not name it. 
- **Gemini rotation, named in the log: twice.** In run `20261217-061428-3d514a` `GEMINI_API_KEY` met a real limit of requests per minute and `GEMINI_API_KEY_2` answered. The other is run `20261217-061009-6e0640`. Gemini rejected `GEMINI_API_KEY`, which had been made invalid in memory, and `GEMINI_API_KEY_2` answered. The incident was resolved.
- **Switch to Groq: four times.** Groq finished the incident in runs `20261217-061639-e76380` and `20261217-060601-e939b8`. In the second: one switch, 11 turns on Groq, one rollback in the whole run, report accepted and verified. The Gemini keys had been made invalid in memory. The rejections by Gemini and the answers by Groq were real.
- **Groq rotation: in all four of those runs**, after real 429 answers (tokens per minute).
- **Safe stop when both providers fail: once**, in run `20261217-055856-393933`. Gemini had rejected all four keys that were set then, and both Groq keys met a rate limit. Nothing had been changed, and the report says "not recovered".
- **Gemini outages: in four runs.** Connections failed, and one request hung for 300 s. The same key answered on the second try each time.

Tests marked **G** are in [`test_gateway.py`](../../tests/integration/test_gateway.py), **Q** in [`test_quota.py`](../../tests/unit/test_quota.py), **A** in [`test_acceptance.py`](../../tests/integration/test_acceptance.py), **C** in [`test_context.py`](../../tests/unit/test_context.py), **M** in [`test_routing_matrix.py`](../../tests/integration/test_routing_matrix.py), **U** in [`test_providers_and_keys.py`](../../tests/unit/test_providers_and_keys.py), **D** in [`test_redirects.py`](../../tests/integration/test_redirects.py), and all others in [`test_router.py`](../../tests/integration/test_router.py). "Pass" is the offline result of 17 December 2026 for the version before the quota gateway. Rows marked "new" were added or changed after it. Run `pytest` for their result.

## With one quota for all keys

This is the default.

| Situation | Expected behaviour | Tests |
|---|---|---|
| Gemini is rate limited for a short time | A wait, then the same key again. No sibling key, no Groq | `test_a_rate_limit_is_waited_for_and_not_avoided_with_another_key` (G) |
| Gemini is rate limited for longer than the router may pause | One request, then Groq. No sibling key | `test_a_long_rate_limit_leads_to_groq_and_not_to_another_key` (G) |
| Gemini's daily quota is used up | One request, then Groq. A later run does not ask Gemini at all | `test_a_spent_daily_quota_is_not_tried_with_the_other_keys` (G) |
| Both providers have used up their daily quota | One request to each, then the run stops | `test_every_key_exhausted_ends_the_run_after_one_request_each` (G), `test_i_spent_quotas_send_one_request_to_each_provider` (A) |
| A key is rejected | The next key answers. Later runs leave the rejected key alone for 15 minutes | `test_a_rejected_key_is_replaced_by_the_next` (G), `test_a_rejected_key_rests_alone` (Q) |
| The keys are declared as `one,one,two,two`, and the first one's daily quota is used up | The third key answers. The second has the same quota as the first | `test_declared_independent_quotas_are_used_one_after_the_other` (G) |
| The number of labels does not match the keys, or a label is not allowed | Refused at the start | `test_labels_that_do_not_fit_the_keys_are_refused` (G) |
| Our own limit has no room | The request waits. If the wait would be too long, Groq is asked without a request to Gemini | `test_no_minute_has_more_requests_than_allowed`, `test_a_wait_that_is_too_long_leads_to_groq_without_a_request` (G) |
| A provider states a lower limit | It is used for a day | `test_the_provider_states_a_lower_limit_and_it_is_kept` (G), `test_a_stated_limit_replaces_the_assumed_one_for_a_day` (Q) |
| The last provider has an outage | Four tries with growing waits | `test_a_server_error_at_groq_is_retried_with_growing_waits` (G) |
| The conversation is too long for Groq's limit of tokens per minute | Older tool results are shortened in Groq's copy only | `test_a_long_conversation_is_shortened_for_groq_only` (G), `test_the_input_is_never_changed` (C) |
| A request is too large even so | It is not repeated, the run ends | `test_a_request_too_large_for_groq_is_not_repeated` |

## With a quota for each key

| Situation | Expected behaviour | Tests | Result |
|---|---|---|---|
| Gemini key 1 works | It answers every request; no other key is used | `test_one_key_is_used_while_it_works` | Pass |
| Gemini key 2 is the one that answers | Used after key 1 fails, and kept | `test_an_expired_key_is_skipped`, `test_a_recovery_on_another_key_names_both_keys` | Pass |
| Gemini key 3 is the one that answers | Used after keys 1 and 2 fail | `test_a_rejected_key_is_skipped` | Pass |
| Gemini key 4 is the one that answers | Used after keys 1 to 3 fail, and kept; Groq is not asked | `test_the_fourth_gemini_key_can_answer_and_stays_in_use` (M) | Pass |
| Gemini key 5 | Read from `GEMINI_API_KEY_5` and treated like the others | `test_exactly_the_documented_key_slots_are_read` (U) | new |
| Daily quota of a key is used up | The key is not used again in the run | `test_an_exhausted_key_is_not_used_again` | Pass |
| A key meets a short rate limit | The key rests for the requested time and can then be used again | `test_a_rate_limited_key_is_used_again_after_its_rest`, `test_keys_rest_and_return` (U) | Pass |
| A key is invalid or expired | The key is skipped and not used again | `test_a_rejected_key_is_skipped`, `test_an_expired_key_is_skipped` | Pass |
| All Gemini keys have no daily quota left | One request for each key, then Groq | `test_groq_takes_over_when_every_gemini_key_is_exhausted` | Pass |
| All Gemini keys are refused (400 invalid key, 401, 402, 403) | One request for each key, then Groq | `test_a_failure_of_all_of_gemini_leads_to_groq` (M) | Pass |
| All Gemini keys are rate limited for longer than the router may pause | One request for each key, no pause, then Groq | `test_a_failure_of_all_of_gemini_leads_to_groq` (M) | Pass |
| The last provider's keys are rate limited again and again | A pause after each, as long as the provider asks, up to 8 attempts | `test_the_last_provider_is_waited_for_as_often_as_it_asks`, `test_no_pause_is_made_after_the_last_attempt` | Pass, and seen live |
| Groq says that it could not read the model's answer (400) | Up to two more tries with the same key, then the run ends. No other key or provider | `test_an_answer_that_groq_cannot_read_is_asked_for_once_more`, `test_a_rate_limit_does_not_use_up_the_retry_of_an_unreadable_answer` | Pass |
| All Gemini keys are rate limited for a short time | One pause and one more try, then Groq | `test_a_short_delay_does_not_make_the_keys_go_round` | Pass |
| Gemini is down (500, 503, lost connection, no answer in time) | One retry with the same key, then Groq | `test_an_outage_is_retried_once_and_then_groq_takes_over`, `test_silence_counts_as_an_outage_and_is_paid_for` | Pass |
| Gemini answers 408 or 504 | The same | `test_a_failure_of_all_of_gemini_leads_to_groq` (M) | Pass |
| A content filter blocks every answer | The model is asked three times, then the run ends. No other key or provider | `test_a_content_filter_that_always_blocks_ends_the_run` in `test_limits_and_failures.py` | new |
| Gemini is down for one request only | The retry succeeds; no switch | `test_a_short_outage_does_not_change_the_provider` | Pass |
| The failure is not one that another key or provider could fix: bad request, redirect, program error, unreadable answer, spent budget | No switch; the run ends | `test_an_invalid_request_is_not_sent_elsewhere`, `test_a_redirect_ends_the_run_and_no_other_key_is_sent` (D), `test_a_program_error_is_not_sent_elsewhere`, `test_an_unreadable_answer_ends_the_run_after_one_retry`, `test_a_spent_budget_stops_the_run_and_does_not_switch` | Pass |
| First Groq key fails (daily quota, per-minute limit, rejected) | The second Groq key is used | `test_groq_keys_rotate_too`, `test_groq_limits_are_recorded_without_the_account`, `test_a_key_that_groq_rejects_costs_nothing` | Pass |
| Groq answers 503 or 498 once | Another try with the same key | `test_a_groq_retry_repeats_the_request_but_not_the_change` (M) | Pass |
| A Gemini request is repeated, with the same or the next key | The repeated request has the same content, with the history and Gemini's signatures | `test_a_gemini_retry_repeats_the_request_but_not_the_change` (M) | Pass |
| The conversation goes from Gemini to Groq | Every tool call and its result is kept, in order; Gemini's signatures are removed | `test_history_keeps_every_call_and_result_when_groq_takes_over` | Pass |
| A Groq request is repeated after the switch | The repeated request has the same content, with the calls made under Gemini and under Groq | `test_a_groq_retry_repeats_the_request_but_not_the_change` (M) | Pass |
| The history has a call without a result, a repeated id or malformed arguments | No switch; the run ends | `test_doubtful_history_is_not_handed_over` (U), `test_a_doubtful_history_prevents_the_switch` | Pass |
| A rollback ran just before a Gemini failure, and Gemini then answers | The rollback runs once | `test_a_gemini_retry_repeats_the_request_but_not_the_change` (M) | Pass |
| A rollback ran just before the switch | The rollback runs once | `test_a_change_made_before_the_switch_is_not_repeated` | Pass |
| A rollback ran under Groq just before a Groq failure | The rollback runs once | `test_a_groq_retry_repeats_the_request_but_not_the_change` (M) | Pass |
| An answer with tool calls is cut off, or repeats an earlier call id | None of its calls runs | `test_calls_that_were_cut_off_are_not_run`, `test_calls_that_groq_cut_off_are_not_run`, `test_a_call_with_a_used_id_is_not_run` | Pass |
| Groq works after the switch | Gemini is not asked again | `test_groq_takes_over_when_every_gemini_key_is_exhausted` | Pass |
| Groq fails in a later turn, when Gemini would answer again | Gemini is still not asked; the run ends | `test_gemini_is_not_asked_again_when_groq_fails_later` (M) | Pass |
| All six keys of the test have no daily quota left | One request for each key, then the run ends as not successful. The error names all six keys, and a change made before is in the audit log once | `test_exhausting_all_six_keys_stops_the_run_and_keeps_the_change` (M) | Pass |
| Both providers are down | Two tries with Gemini and four with Groq, then the run ends as not successful | `test_an_outage_of_both_providers_stops_the_run` (M) | new. Before, each had two tries |
| Gemini has no quota left, and Groq rejects both keys or has no key | The run ends as not successful | `test_the_run_stops_when_no_provider_is_left`, `test_without_a_groq_key_the_run_stops` | Pass |
| Keys keep failing | At most 8 attempts for one model request, over all keys and providers | `test_attempts_are_capped_across_keys_and_providers`, `test_a_short_delay_does_not_make_the_keys_go_round` | Pass |
| Event "request failed" | Names the key, reason, HTTP status, limit, delays and attempt; nothing is invented | `test_a_rate_limit_is_recorded_with_what_the_provider_said`, `test_what_the_provider_does_not_say_is_not_invented` | Pass |
| Event "request recovered" | Names the failed keys and the key that answered | `test_a_recovery_on_another_key_names_both_keys`, `test_recovery_on_the_same_key_and_on_the_fallback`, `test_a_recovery_on_the_second_groq_key_names_every_failed_key` (M) | Pass |
| Event "provider switched" | Comes after the failures and before the recovery; names both models and the reason for each key | `test_the_switch_event_names_both_models_and_the_reason_for_each_key` (M) | Pass |
