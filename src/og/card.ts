/** Preview cards (1200×630 SVG): a locator map beside an area's officials, or one official's seats. */
import { fmtDate, officeTitle, personTitle, roleTitles, sortTerms, status, termDates } from '../terms'
import type { Area, AreaResponse, PersonResponse, Term } from '../types'
import { pathD, projector, type Shape, type Shapes } from './shapes'
import { ACCENT, BG, EDGE, H, INK, MUTED, PANEL, W, clip, rect, text, textWidth, wrap } from './svg'

export interface CardOpts {
  site: string
  host: string
}

const MAP = { x: 40, y: 40, w: 500, h: 550 }
const X = 584
const TEXT_W = W - X - 48

/** `focus` filled, among its siblings, within its parent; null if it has no outline. */
function map(shapes: Shapes, focus: string, siblings: string[], parent: string | null): string | null {
  const f = shapes.get(focus)
  if (!f) return null
  const p = parent ? shapes.get(parent) : undefined
  const project = projector([p ?? f], { x: MAP.x + 20, y: MAP.y + 20, w: MAP.w - 40, h: MAP.h - 40 })
  const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== focus)
  return [
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    p && `<path d="${pathD(p, project)}" fill="#27313a" stroke="#6b7883" stroke-width="1.5" stroke-linejoin="round"/>`,
    `<path d="${others.map(s => pathD(s, project)).join('')}" fill="#27313a" stroke="${EDGE}" stroke-width="1" stroke-linejoin="round"/>`,
    `<path d="${pathD(f, project)}" fill="${ACCENT}" fill-opacity="0.85" stroke="${ACCENT}" stroke-width="2" stroke-linejoin="round"/>`,
  ].filter(Boolean).join('')
}

/** The area within its parent; an area with no outline (some districts) shows its parent instead. */
function locator(shapes: Shapes, { area, ancestors }: Pick<AreaResponse, 'area' | 'ancestors'>, siblings: Area[]): string {
  const [parent, grandparent] = ancestors.slice().reverse()
  return map(shapes, area.id, siblings.map(a => a.id), parent?.id ?? null)
    ?? (parent && map(shapes, parent.id, [], grandparent?.id ?? null))
    ?? ''
}

function frame(body: string, { site, host }: CardOpts): string {
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`,
    rect(0, 0, W, H, BG),
    text(X, 78, site, 22, { fill: MUTED, weight: 600 }),
    body,
    text(X, H - 44, host, 20, { fill: MUTED, weight: 600 }),
    '</svg>',
  ].join('')
}

/** Title and subtitle lines from `y`; returns the next free `y`. */
function heading(title: string, subtitle: string): { svg: string, y: number } {
  let y = 148
  const out: string[] = []
  for (const line of wrap(title, TEXT_W, 48, 600, 2)) {
    out.push(text(X, y, line, 48, { weight: 600 }))
    y += 56
  }
  y -= 16
  for (const line of wrap(subtitle, TEXT_W, 24, 400, 2)) {
    out.push(text(X, y, line, 24, { fill: MUTED }))
    y += 32
  }
  return { svg: out.join(''), y: y + 28 }
}

/** What a term's holder is called within its own jurisdiction: "Mayor", "Ward E", "District 5, Chair". */
export function shortTitle(t: Term): string {
  const roles = roleTitles(t.roles)
  const j = t.office.jurisdiction.name
  const own = t.seat.id === t.office.id
    ? officeTitle(t.office.type, t.office.name, j).replace(`${j} `, '').replace(` of ${j}`, '')
    : t.seat.label
  // At-large says nothing that "Mayor" or "Council President" doesn't.
  return roles.length && t.seat.area_id === t.office.jurisdiction_id ? roles.join(', ') : [own, ...roles].join(', ')
}

const KIND: Record<string, string> = {
  state: 'State', county: 'County', muni: 'Municipality', ward: 'Ward', commissioner_district: 'Commissioner district',
}

/** "Ward · Jersey City, Hudson County" */
export function areaSubtitle(r: AreaResponse): string {
  const up = r.ancestors.filter(a => a.kind !== 'state').reverse().map(a => a.name)
  return [KIND[r.area.kind] ?? r.area.kind.replace(/_/g, ' '), up.join(', ') || (r.area.kind !== 'state' && 'New Jersey')]
    .filter(Boolean).join(' · ')
}

/** The area's own officials (its jurisdiction's, or a ward's or district's), current then upcoming. */
export function ownTerms(r: AreaResponse): Term[] {
  return sortTerms(r.terms.filter(t =>
    (t.office.jurisdiction_id === r.area.id || t.seat.area_id === r.area.id) && status(t) !== 'past'))
}

const LINE = 38

export function areaCard(r: AreaResponse, siblings: Area[], shapes: Shapes, o: CardOpts): string {
  const { svg, y: y0 } = heading(r.area.name, areaSubtitle(r))
  const terms = ownTerms(r)
  const room = Math.floor((H - 96 - y0) / LINE) + 1
  const shown = terms.length > room ? terms.slice(0, room - 1) : terms
  let y = y0
  const lines = shown.map(t => {
    const name = clip(t.person.name, TEXT_W * 0.6, 24, 600)
    const w = textWidth(name, 24, 600) + 14
    const soon = status(t) === 'upcoming'
    const note = soon ? `${shortTitle(t)}, from ${fmtDate(t.start_date!)}` : shortTitle(t)
    const line = text(X, y, name, 24, { weight: 600 }) + text(X + w, y, clip(note, TEXT_W - w, 20), 20, { fill: soon ? ACCENT : MUTED })
    y += LINE
    return line
  })
  if (shown.length < terms.length) lines.push(text(X, y, `+ ${terms.length - shown.length} more`, 22, { fill: ACCENT, weight: 600 }))
  if (!terms.length) lines.push(text(X, y, 'Who represents it, and since when', 24, { fill: INK }))
  return frame(locator(shapes, r, siblings) + svg + lines.join(''), o)
}

/** `seat`: the area their main (first, by `sortTerms`) seat represents, and its siblings. */
export function personCard(p: PersonResponse, seat: AreaResponse, siblings: Area[], shapes: Shapes, o: CardOpts): string {
  const terms = sortTerms(p.terms)
  const main = terms[0]
  const title = personTitle(main)
  const { svg, y: y0 } = heading(p.person.name, title)
  let y = y0
  const lines: string[] = []
  const add = (s: string, size = 24, fill = INK) => {
    lines.push(text(X, y, clip(s, TEXT_W, size), size, { fill }))
    y += LINE
  }
  const roles = title === main.title ? roleTitles(main.roles) : [main.title]
  if (roles.length) add(roles.join(', '), 26, ACCENT)
  const dates = termDates(main)
  if (dates) add(dates[0].toUpperCase() + dates.slice(1))
  for (const t of terms.slice(1, 4)) {
    add(`${{ current: 'Also', upcoming: 'Next', unconfirmed: 'Also', past: 'Formerly' }[status(t)]}: ${t.title}`, 20, MUTED)
  }
  return frame(locator(shapes, seat, siblings) + svg + lines.join(''), o)
}

/** The site's own card: the state and its counties. */
export function siteCard(title: string, subtitle: string, state: Area, counties: Area[], shapes: Shapes, o: CardOpts): string {
  const { svg } = heading(title, subtitle)
  const f = shapes.get(state.id)
  if (!f) return frame(svg, o)
  const project = projector([f], { x: MAP.x + 20, y: MAP.y + 20, w: MAP.w - 40, h: MAP.h - 40 })
  const d = counties.map(a => shapes.get(a.id)).filter((s): s is Shape => !!s).map(s => pathD(s, project)).join('')
  return frame([
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    `<path d="${d}" fill="${ACCENT}" fill-opacity="0.2" stroke="${ACCENT}" stroke-width="1.5" stroke-linejoin="round"/>`,
    svg,
  ].join(''), o)
}
