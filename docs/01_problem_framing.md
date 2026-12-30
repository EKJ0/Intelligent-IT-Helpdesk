# HelpWise AI — Problem framing

## Problem and scope

Students and staff can describe the same IT fault in different ways. For example, a student who cannot reach a campus resource from home may never mention the VPN. An agent must interpret the symptoms, assess urgency and search for guidance. Repeating this work for familiar issues can delay responses, while a mistaken assignment can delay specialist help.

HelpWise AI covers university IT support from the initial request through resolution, feedback and closure. It can suggest approved guidance for routine issues. Granting access, repairing infrastructure and managing security incidents remain outside the automated service.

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
| IT manager | Maintains category rules and technician records, and reviews workload and service quality. |

## Conventional manual workflow

The [level 0 data-flow diagram](../HelpWise-DFD/03_level_0.png) provides the baseline. The ticket system stores records and history. Staff make the decisions. The following path assumes a complete request, an available technician and a successful first fix.

| Process | Normal action |
| --- | --- |
| 1.0 Register (FR-01 to FR-03) | The requester submits the form and receives a ticket ID. |
| 2.0 Classify and prioritise (FR-06, FR-07) | The agent selects a category and applies priority rules using impact and urgency. |
| 3.0 Assign (FR-08) | The agent checks expertise and workload, then assigns the ticket. |
| 4.0 Resolve (FR-09 to FR-11) | The technician investigates, records the fix and sends a resolution notice. |
| 5.0 Close or reopen (FR-12) | The requester confirms success and the helpdesk closes the ticket. |

### Normal ticket state path

```mermaid
stateDiagram-v2
    [*] --> Open : Request registered
    Open --> Classified : Category and priority set
    Classified --> Assigned : Technician selected
    Assigned --> InProgress : Work begins
    InProgress --> Resolved : Fix communicated
    Resolved --> Closed : Requester confirms success
    Closed --> [*]
```

These states describe the manual process. Resolution records a proposed fix. Closure records the requester's confirmation.

### Deviations requiring intervention

| Deviation | Intervention |
| --- | --- |
| Essential details are missing | The agent asks for the affected service and error message before assigning the ticket. |
| Several users report the same outage | The agent reassesses impact and alerts the responsible IT team. |
| The assigned technician lacks the required expertise | The agent reassigns the ticket with its work notes. |
| The requester reports that the fix failed | The helpdesk reopens the ticket and the technician resumes investigation. |

## Intelligent assistance and human responsibility

The [Flask prototype](../app.py) uses all-MiniLM-L6-v2 to match descriptions to approved articles by meaning. This can reduce repeated searches when users describe familiar symptoms in different words. Similarity alone cannot establish the cause or urgency of a fault.

The prototype records a qualifying match as `solution_suggested`. Helpful feedback changes it to `resolved`. A weak, risky or contested match stays `escalated` until a person has reviewed it. Failed feedback hands the ticket to staff. The prototype currently assigns a fixed VPN category and implements only part of the manual lifecycle.

Staff remain responsible for classification, priority, assignment, sensitive decisions and complex diagnosis. They also review misleading suggestions and decide which guidance to approve.

## Quantitative and qualitative observations

The following are proposed observations for synthetic or properly anonymised cases. They are not findings from university operations or interviews.

- **Quantitative observations** measure frequency or duration. Compare median time from registration to first useful guidance across manual and assisted cases using timestamped records. Measure escalation rate as escalated tickets divided by all tickets in the same cohort. Check suggestion accuracy against independently labelled acceptable articles.
- **Qualitative observations** explain why a case took a particular course. Review descriptions, work notes and feedback for ambiguous wording, missing context or unclear instructions. For example, a VPN guide may be relevant but omit the requester's operating system.

Review both types together. A low escalation rate can hide unresolved issues when requesters leave no feedback. The [dashboard](10_monitoring.md) separates benchmark results and ticket snapshots. Neither alone establishes service improvement.
