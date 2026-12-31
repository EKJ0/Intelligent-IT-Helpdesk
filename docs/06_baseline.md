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

- Each accepted full form starts open. The rules only supply advice. Later [article feedback](08_feedback_and_balance.md) can close an unassigned open ticket.
- The ticket stores the queue, the rule and the article that was shown. Helpdesk agents can filter by support queue.
- The queue is a hint. Staff still set the category and priority and assign the technician (FR-06 to FR-08).
- The baseline only returns a decision. It has no function that could change accounts, passwords, devices or files.

## Comparison with the intelligent component

The [offline benchmark](../evaluation/README.md) compares these rules with calibrated semantic retrieval using the same seeded articles and synthetic text. It uses 46 calibration cases and 46 held-out cases. The [recorded results](../evaluation/results.json) include individual predictions. A target is an eligible article ID or a handoff to staff. Compare correct article IDs, missed positives and incorrect releases on staff cases. Report counts alongside rates.

The benchmark also runs the complete decision process. It shows the same articles as the rules and adds correct proposals for the reviewer. The live demo adds incident history and random checks. Its [ticket snapshots](10_monitoring.md) answer a different question. Neither exercise measures university service outcomes.

## Limits

- The rules know only listed English words. Paraphrases, spelling mistakes and other languages can miss a rule.
- The rules do not understand sentences. "My VPN never disconnects" would still match A1. The ticket stays open, so staff can correct this.
- The stop rules are careful and send some harmless requests to staff.
- The rules can miss a sensitive request that uses unknown words.
