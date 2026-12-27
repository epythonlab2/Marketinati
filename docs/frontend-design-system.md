# Frontend design system

Marketinati uses a dark-first, navy-and-teal visual system. Shared tokens and CSS primitives live in `src/index.css`.

## Design principles

- Use deep navy for the application background and layered blue surfaces.
- Use teal for primary actions, links, focus indicators, and selected states.
- Use semantic status colors only for success, warning, danger, and informational feedback.
- Keep text contrast high and use muted text only for supporting information.
- Prefer consistent shared classes over one-off styles.

## Color tokens

Use CSS variables for component styling:

| Token | Purpose |
| --- | --- |
| `--app-bg` | Main application background |
| `--surface-1`, `--surface-2`, `--surface-3` | Layered surfaces |
| `--text-primary`, `--text-secondary`, `--text-muted` | Text hierarchy |
| `--accent`, `--accent-hover`, `--accent-active` | Teal interaction states |
| `--border-subtle`, `--border-default`, `--border-strong` | Borders |
| `--success`, `--warning`, `--danger`, `--info` | Feedback states |

Tailwind utilities are also available for the brand palette, such as `bg-brand-400`, `text-brand-400`, and `border-brand-700`.

## Buttons

Combine the base class with one variant and an optional size:

```jsx
<button className="btn btn-primary">Create research</button>
<button className="btn btn-secondary">Cancel</button>
<button className="btn btn-ghost btn-sm">View details</button>
<button className="btn btn-danger">Delete</button>
```

Available variants: `btn-primary`, `btn-secondary`, `btn-ghost`, `btn-danger`. Sizes: `btn-sm`, `btn-lg`.

## Form controls

Use a label, control, and optional hint or error message:

```jsx
<div className="field">
  <label className="field-label" htmlFor="market-name">Research name</label>
  <input
    className="form-control"
    id="market-name"
    name="marketName"
    placeholder="e.g. Online grocery delivery"
  />
  <p className="field-hint">Give this research a short, recognizable name.</p>
</div>
```

Use `form-control` for inputs and selects. Add `form-textarea` for a resizable textarea. Set `aria-invalid="true"` and render `field-error` when validation fails.

## Surfaces and feedback

- `surface`: simple bordered surface.
- `card`: elevated content card.
- `divider`: subtle horizontal separator.
- `badge`, `badge-success`, `badge-warning`, `badge-danger`: compact status labels.
- `alert`, `alert-success`, `alert-warning`, `alert-danger`, `alert-info`: inline feedback.

## Accessibility and behavior

- Use semantic HTML elements and associate every form label with its control.
- Keep visible keyboard focus. Do not remove focus outlines without providing an equivalent.
- Use `aria-invalid` and connect validation messages with `aria-describedby`.
- Respect reduced-motion preferences; the global stylesheet already reduces animation for those users.
- Always provide disabled and loading states for actions when the workflow requires them.
- Do not communicate status through color alone; include text or an accessible label.
