"""Which actions may run without a person? The grid is explained in README.md.

An action runs automatically only if its stakes are low and it is easy to reverse.
Unknown actions are never automatic.
"""
# action: (stakes, reversibility, who decides, label)
GRID = {
    'show_low_risk_article': ('low', 'easy', 'system', 'Show a certain, low-risk article'),
    'hold_for_review': ('low', 'easy', 'system', 'Hold a suggestion for review'),
    'hand_over_to_staff': ('low', 'easy', 'system', 'Hand a ticket over to staff'),
    'close_ticket': ('low', 'hard', 'requester', 'Close a ticket'),
    'show_other_article': ('high', 'easy', 'helpdesk', 'Show an uncertain or sensitive article'),
    'switch_ai_on': ('high', 'easy', 'administrator', 'Switch the AI on again'),
    'unlock_account': ('high', 'hard', 'second person', 'Unlock a HelpWise account'),
    'erase_ticket_text': ('high', 'hard', 'second person', 'Erase the text of a ticket'),
}


def automatic(action):
    """True only for a known action with low stakes that is easy to reverse."""
    return action in GRID and GRID[action][:2] == ('low', 'easy')
