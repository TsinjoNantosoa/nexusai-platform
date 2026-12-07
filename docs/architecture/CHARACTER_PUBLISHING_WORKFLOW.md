# Character Publishing Workflow

| Status | Meaning | Public catalogue |
| --- | --- | --- |
| `draft` | Creator-owned editable work | No |
| `pending_review` | Submitted for moderation | No |
| `published` | Approved and visible only when public release is enabled | Conditional |
| `rejected` | Returned for creator changes | No |
| `suspended` | Removed by moderation | No |
| `archived` | Creator or moderation archived the character | No |

The release decision requires the existing admin role, a CSRF token and a server-side public-release gate. No browser flag can enable public publication.
