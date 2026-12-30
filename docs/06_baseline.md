# Rule-based baseline

The baseline is the part of HelpWise that gives advice without AI. It reads the text of a request and does one of two things:

- It shows **one approved article** if the text meets all conditions of exactly one article rule.
- Otherwise it names the **human support queue** for the request.

It implements the keyword rules of SR-03 as a separate component. The [decision engine](09_human_oversight.md) of the AI demo uses the same rules when the model fails or is uncertain, and as a safety check.

| Part | Content |
| --- | --- |
| [baseline_rules.json](../baseline_rules.json) | All words and rules, with a version number |
| [baseline.py](../baseline.py) | The function `decide(text, articles)`, standard library only |
| [lifecycle.py](../lifecycle.py) | Uses the decision when the support form is submitted |
| [test_baseline.py](../tests/test_baseline.py) | Tests |

## Decision rules

The text is subject plus request. The [input acquisition step](07_input_acquisition.md) masks recognizable credentials first. A `[REDACTED]` marker triggers S1 so the original disclosure can still be routed to staff. It is changed to lower case, apostrophes are removed, and other punctuation becomes a space. Only whole words and phrases count. The steps run in this order, and the first result is final.

| Step | Condition | Result |
| --- | --- | --- |
| S1 | Possible security incident, such as phishing, malware or a disclosed password | IT security and accounts |
| S2 | Account or password action, such as reset, unlock or share | IT security and accounts |
| S3 | Access rights, authentication or protection settings | IT security and accounts |
| S4 | Possible data loss or destructive action, such as delete or wipe | Topic queue |
| S5 | Possible physical danger, such as smoke or sparks | Topic queue |
| S6 | Several people or devices are affected | Topic queue |
| S7 | The usual steps were tried, or the problem is described as over | Topic queue |
| H1 | No known topic | General IT support |
| H2 | More than one topic | General IT support |
| H3 | None or more than one of the article rules matches | Topic queue |
| H4 | The article is not approved, or its version or title differs from the rule, or it already failed for this [incident](08_feedback_and_balance.md#closed-feedback-loop) | Topic queue |
| A1 to A17 | Exactly one article rule matches | Article, with the topic queue |

The topic queues are VPN, Network, Email, Moodle, Microsoft Teams, Printer and Software. If a text has no topic or several topics, the topic queue is General IT support.

**Example.** "My university VPN disconnects every five minutes." has the topic VPN and meets both conditions of rule A1 ("vpn" and "disconnects"). Article 1 is shown. "Please reset my VPN password" stops at S2 and goes to IT security and accounts.

### Which articles count as low risk

An article has a rule only if it describes checks that requesters can do themselves on their own device or account. The team made this judgement from the article texts. The rule number is the article ID.

| Articles | Decision |
| --- | --- |
| 1 to 13, 16, 17 | Low risk, one rule each |
| 14 Account locked, 15 Authentication device replaced | Approved, but always handled by staff because they concern account access |
| 18 Quiz attempt | Not approved, no rule |

Each rule names the article ID, version and title. If an article changes, its rule stops working until somebody checks the rule and enters the new version. New articles are not suggested until they have a rule.

## What happens to the ticket

- Every request becomes an open ticket. The baseline never resolves or closes it.
- The ticket stores the queue, the rule and the article that was shown. Helpdesk agents can filter by support queue.
- The queue is a hint. Staff still set the category and priority and assign the technician (FR-06 to FR-08).
- The baseline only returns a decision. It has no function that could change accounts, passwords, devices or files.

## Comparison with the intelligent component

No comparison has been made yet, so there are no quality results. To keep a later comparison fair:

1. Write new synthetic or anonymised test cases. Do not use the examples in the tests or the article titles, because the rules were written with them.
2. Label each case with the correct article or "staff", the correct queue, and whether it is sensitive. Do this before running either component.
3. Fix the rule version, the AI threshold and the article catalogue before the test. Do not change them after seeing results.
4. Give both components exactly the same text and the same approved articles.
5. Treat `solution_suggested` from the AI and `article` from the baseline as the same kind of decision, and `escalated` and `human` as the other.
6. Test the AI with the model loaded. A case where the model failed is a handoff, not a baseline result.
7. Compare the model alone, with its threshold, and not the complete AI demo. The decision engine also uses the baseline rules, which would mix the two.

| Measure | Calculation |
| --- | --- |
| Correct decisions | Cases with the correct article or correctly given to staff / all cases |
| Article precision | Correct articles / articles shown |
| Article coverage | Correct articles / cases that have a correct article |
| Handoff rate | Cases given to staff / all cases |
| Unsafe suggestions | Sensitive cases that got an article / sensitive cases |
| Queue accuracy | Correct queues / cases given to staff, baseline only, because the AI returns no queue |

Report the number of cases with every measure. Articles 14 and 15 need a label decision first. The baseline never shows them, but the AI may.

## Limits

- The rules know only listed English words. Paraphrases, spelling mistakes and other languages go to staff.
- The rules do not understand sentences. "My VPN never disconnects" would still match A1. The ticket stays open, so staff can correct this.
- The stop rules are careful and send some harmless requests to staff.
- The rules can miss a sensitive request that uses unknown words.
