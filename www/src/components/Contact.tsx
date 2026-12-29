/** Public contact details (`Contact`): in full on a person's page, and their email and first phone on hover cards. */
import { fmtDate } from '../../../src/terms'
import type { Contact } from '../../../src/types'

const PHONE = /^\((\d{3})\) (\d{3})-(\d{4})(?: ext\. (\d+))?$/

/** `tel:` for '(201) 795-6001 ext. 6008': the number, a pause, then the extension. */
export function tel(phone: string): string | null {
  const m = phone.match(PHONE)
  return m && `tel:+1${m[1]}${m[2]}${m[3]}${m[4] ? `,${m[4]}` : ''}`
}

const host = (url: string) => new URL(url).hostname.replace(/^www\./, '')

export const Phone = ({ phone }: { phone: string }) => {
  const href = tel(phone)
  return href ? <a className="phone" href={href}>{phone}</a> : <span className="phone">{phone}</span>
}

const Email = ({ email }: { email: string }) => <a className="email" href={`mailto:${email}`}>{email}</a>

/** Everything a contact has: email, contact form and web page, then each place to write or call. */
export function ContactDetails({ contact }: { contact: Contact }) {
  const { web, email, form, locations, sources, checked, notes } = contact
  return (
    <div className="contact">
      {(email || form || web) && (
        <p className="reach">
          {email && <Email email={email} />}
          {form && <a href={form} target="_blank" rel="noreferrer">Contact form</a>}
          {web && <a href={web} target="_blank" rel="noreferrer">{host(web)}</a>}
        </p>
      )}
      {locations.length > 0 && (
        <ul className="locations">
          {locations.map((l, i) => (
            <li key={i}>
              {l.label && <div className="label">{l.label}</div>}
              {l.address && <div className="address">{l.address}</div>}
              {(l.phone || l.fax) && (
                <div>
                  {l.phone && <Phone phone={l.phone} />}
                  {l.fax && <span className="muted"> · fax {l.fax}</span>}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {notes && <p className="muted">{notes}</p>}
      <details>
        <summary>As published by {[...new Set(sources.map(host))].join(', ')}; checked {fmtDate(checked)}</summary>
        <ul>{sources.map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url}</a></li>)}</ul>
      </details>
    </div>
  )
}

/** Their email and first phone, or failing those, a contact form: for a hover card. */
export function ContactLine({ contact }: { contact: Contact }) {
  const phone = contact.locations.find(l => l.phone)?.phone
  const { email, form } = contact
  if (!phone && !email && !form) return null
  return (
    <div className="contact-line">
      {email && <Email email={email} />}
      {phone && <Phone phone={phone} />}
      {!email && !phone && form && <a href={form} target="_blank" rel="noreferrer">Contact form</a>}
    </div>
  )
}
