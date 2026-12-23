# Email run reports

EmbITE can email an organized summary after every validation run.

## Configuration

Add an `email:` section to your project `config/project.yaml` (or nest the same keys under `reporting.email:`).

| Key | Description |
|-----|-------------|
| `enabled` | `true` to send mail after each run |
| `smtp_host` | SMTP server hostname |
| `smtp_port` | SMTP port (587 for STARTTLS, 465 for SSL) |
| `use_tls` | Use STARTTLS (typical for port 587) |
| `use_ssl` | Use SMTP SSL (typical for port 465) |
| `username` | SMTP login; defaults to `from` if omitted |
| `from` | Sender address |
| `to` | List of primary recipients (or comma-separated string) |
| `cc` | Optional list of CC recipients |
| `subject` | Template with `{project}` and `{status}` placeholders |
| `attach_html` | Attach the standalone HTML report file (default `true`) |
| `attach_log` | Also attach the plain-text run log (default `false`) |

**From, to, and cc are never hard-coded in EmbITE** — only in your project YAML.

## SMTP password

Do not put the SMTP password in `project.yaml`.

Set it in the environment before running EmbITE:

```bash
export EMBITE_SMTP_PASSWORD='your-smtp-or-app-password'
```

For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833) with 2FA enabled.

## Example (Raspberry Pi 5 project)

```yaml
email:
  enabled: true
  smtp_host: smtp.gmail.com
  smtp_port: 587
  use_tls: true
  from: your-sender@gmail.com
  to:
    - team@example.com
  cc:
    - manager@example.com
  subject: "EmbITE run {project} - {status}"
  attach_log: true
```

## Email contents

The message includes:

- Overall PASS / FAIL / BLOCKED status
- Test selection (`tests` list or `--suite` name)
- DUT host and board profile block
- Per-test-file table of each DSL action and result
- **Attachment:** styled HTML report (`report/runs/<run>.html`) — open in any browser
- Optional second attachment: plain-text run log when `attach_log: true`

Console output confirms delivery or prints an error if sending fails (the run log is still written).