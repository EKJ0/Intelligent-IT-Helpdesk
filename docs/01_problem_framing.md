# HelpWise AI — Problem framing

## Problem and scope

Students and staff can describe the same IT fault in different ways. For example, a student who cannot reach a campus resource from home may never mention the VPN. An agent must interpret the symptoms, assess urgency and search for guidance. Repeating this work for familiar issues can delay responses, while a mistaken assignment can delay specialist help.

HelpWise AI covers university IT support from the initial request through resolution, feedback and closure. It can suggest approved guidance for routine issues. Staff handle diagnosis, security incidents and infrastructure repair. A two-person control covers unlocking a local HelpWise account and erasing ticket text. Use synthetic data only.

## Objectives

- Reduce the time requesters wait for useful guidance on recurring issues.
- Keep each ticket traceable so staff can identify its owner, status and previous actions.
- Preserve access to human support when a suggestion is unavailable or fails.
- Evaluate whether suggestions are relevant and identify cases where they mislead users.

## Stakeholders

| Stakeholder | Responsibility and need |
| --- | --- |
| Requester (student or staff member) | Describes the problem, follows progress and confirms whether the fix worked. |
| Helpdesk agent | Checks details, assesses impact and urgency, and selects a suitable technician. |
| Support technician | Investigates the fault, records actions and communicates the resolution. |
| Administrator (IT manager) | Maintains category rules and technician records, and reviews workload and service quality. |

## Conventional helpdesk

The [DFDs](03_dfd/README.md) use one process hierarchy. Processes 1.0–3.0 cover local access, the full form, desk work and reporting. The full form works without the model. A deterministic [baseline](06_baseline.md) offers a support queue and sometimes an approved article. The submission always creates an open desk ticket. The queue does not assign a person.

| Stage | Normal work | When the normal path fails |
|---|---|---|
| 1.2–1.4 · Intake | A requester submits the form and receives an ID. The signed-in owner can track progress. | Field errors prevent registration. A confirmation transport error can leave the ID available. |
| 2.1–2.3 · Triage | The agent selects category, urgency and impact. A rule sets priority and due time. Classification leaves the case open. The agent selects an eligible technician. | A missing rule blocks classification. Without an available skilled technician the case waits. |
| 2.4–2.5 · Investigation | An assigned technician records notes and can request information. | A reply can include one file. The technician resumes with a note after the reply. |
| 3.1–3.3 · Resolution | The technician records cause and steps. The owner confirms success. Managers inspect volume and service quality. | An unsuccessful fix clears the current resolution and returns the case to the same technician. No answer leaves it resolved. |

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Open : classify
    Open --> Assigned : assign
    Assigned --> Working : note
    Open --> Working : note after reopening
    Assigned --> Waiting : question
    Open --> Waiting : question after reopening
    Working --> Waiting : question
    Waiting --> Waiting : reply
    Waiting --> Working : note after reply
    Working --> Resolved : fix
    Assigned --> Resolved : direct fix
    Open --> Resolved : fix after reopening
    Resolved --> Closed : solved
    Resolved --> Open : not solved
    Open --> Closed : helpful desk article before assignment
    Closed --> [*]
```

Working represents `in progress` and Waiting represents `waiting for reply`. See [lifecycle.py](../lifecycle.py) for transition guards.

## Intelligent assistance and human responsibility

Process 4.0 adds a signed-in description-only demo and shared article feedback. For example, “The library database works on campus but fails at home” might resemble remote-access guidance even without a VPN keyword. The [agent](05_smart_architecture.md) may offer a low-risk article. It cannot determine actual access rights or repair the connection.

The demo starts `escalated` with a pending review. A release sets `solution_suggested`. A helpful answer sets `resolved` without the desk confirmation step. A failed answer, request for a person or reviewer handover converts the ticket to open desk work. By contrast, helpful feedback on an unassigned open full-form article closes that desk ticket directly. Process 5.0 covers monitoring, recovery and governance. Administrators manage the catalogue and respond to alarms.

## Quantitative and qualitative observations

The following are proposed observations for synthetic or properly anonymised cases. They are not findings from university operations or interviews.

- **Quantitative observations** measure frequency or duration. Compare median time from registration to first useful guidance across manual and assisted cases using timestamped records. Measure escalation rate as escalated tickets divided by all tickets in the same cohort. Check suggestion accuracy against independently labelled acceptable articles.
- **Qualitative observations** explain why a case took a particular course. Review descriptions, work notes and feedback for ambiguous wording, missing context or unclear instructions. For example, a VPN guide may be relevant but omit the requester's operating system.

Review both types together. A low escalation rate can hide unresolved issues when requesters leave no feedback. The [dashboard](10_monitoring.md) separates benchmark results and ticket snapshots. Neither alone establishes service improvement.
