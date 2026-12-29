/** Preview cards (1200×630 SVG): a locator map beside an area's officials, or one official's seats. */
import { shownAt } from '../areas'
import { KIND, STATE_DISTRICTS } from '../kinds'
import { fmtDate, officeTitle, personTitle, roleTitles, sortTerms, status, termDates } from '../terms'
import type { Area, AreaResponse, PersonResponse, Term } from '../types'
import { around, bounds, pathD, projector, type Shape, type Shapes } from './shapes'
import { ACCENT, BG, EDGE, H, INK, MUTED, PANEL, W, clip, rect, text, textWidth, wrap } from './svg'

export interface CardOpts {
  site: string
  host: string
}

const MAP = { x: 40, y: 40, w: 500, h: 550 }
const X = 584
const TEXT_W = W - X - 48

/** Where a map is drawn in its panel. */
const BOX = { x: MAP.x + 20, y: MAP.y + 20, w: MAP.w - 40, h: MAP.h - 40 }
/** The share of a zoomed map's width or height its focus takes up. */
const ZOOM = 0.25

/** `focus` filled, among its siblings, within its parent (or if `zoom`, the part around it); null if it has no outline. */
function map(shapes: Shapes, focus: string, siblings: string[], parent: string | null, zoom = false): string | null {
  const f = shapes.get(focus)
  if (!f) return null
  const p = parent ? shapes.get(parent) : undefined
  const extent = !p ? bounds(f) : zoom ? around(bounds(f), bounds(p), ZOOM, BOX) : bounds(p)
  const project = projector(extent, BOX)
  const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== focus)
  return [
    `<clipPath id="map">${rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14)}</clipPath>`,
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    '<g clip-path="url(#map)">',
    p && `<path d="${pathD(p, project)}" fill="#27313a" stroke="#6b7883" stroke-width="1.5" stroke-linejoin="round"/>`,
    `<path d="${others.map(s => pathD(s, project)).join('')}" fill="#27313a" stroke="${EDGE}" stroke-width="1" stroke-linejoin="round"/>`,
    `<path d="${pathD(f, project)}" fill="${ACCENT}" fill-opacity="0.85" stroke="${ACCENT}" stroke-width="2" stroke-linejoin="round"/>`,
    '</g>',
  ].filter(Boolean).join('')
}

/** The area within its parent; an area with no outline (some districts) shows its parent instead. */
function locator(shapes: Shapes, { area, ancestors }: Pick<AreaResponse, 'area' | 'ancestors'>, siblings: Area[]): string {
  const [parent, grandparent] = ancestors.slice().reverse()
  return map(shapes, area.id, siblings.map(a => a.id), parent?.id ?? null, STATE_DISTRICTS.includes(area.kind))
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

/**
 * What a term's holder is called on the page of the area `here`: "Mayor", "Ward E", "District 5, Chair" on their
 * jurisdiction's, "Commissioner, Chair" on their own district's.
 */
export function shortTitle(t: Term, here: string): string {
  const roles = roleTitles(t.roles)
  const j = t.office.jurisdiction.name
  const own = t.seat.id === t.office.id || (t.seat.area_id === here && here !== t.office.jurisdiction_id)
    ? officeTitle(t.office.type, t.office.name, j).replace(`${j} `, '').replace(` of ${j}`, '').replace(` from ${j}`, '')
    : t.seat.label
  // At-large says nothing that "Mayor" or "Council President" doesn't.
  return roles.length && t.seat.area_id === t.office.jurisdiction_id ? roles.join(', ') : [own, ...roles].join(', ')
}

/** "Ward · Jersey City, Hudson County"; "Congressional district · New Jersey · 1993–2003" */
export function areaSubtitle(r: AreaResponse): string {
  const up = r.ancestors.filter(a => a.kind !== 'state').reverse().map(a => a.name)
  const years = r.area.end_date && `${r.area.start_date?.slice(0, 4) ?? ''}–${r.area.end_date.slice(0, 4)}`
  return [KIND[r.area.kind] ?? r.area.kind.replace(/_/g, ' '), up.join(', ') || (r.area.kind !== 'state' && 'New Jersey'), years]
    .filter(Boolean).join(' · ')
}

/**
 * The area's own officials (its jurisdiction's, or a ward's or district's), current then upcoming: the first `room` (or
 * one fewer, to leave room for saying there are more), and how many more there are. A state's are just the statewide ones.
 * An earlier map's district's are those of its map's last day.
 */
export function ownTerms(r: AreaResponse, room: number): { shown: Term[], more: number } {
  const at = shownAt(r.area)
  const own = sortTerms(r.terms.filter(t =>
    (t.office.jurisdiction_id === r.area.id || t.seat.area_id === r.area.id) && status(t, at) !== 'past'), at)
  const lead = r.area.kind === 'state' ? own.filter(t => t.seat.area_id === r.area.id) : own
  const shown = lead.slice(0, own.length > Math.min(room, lead.length) ? room - 1 : room)
  return { shown, more: own.length - shown.length }
}

const LINE = 38

export function areaCard(r: AreaResponse, siblings: Area[], shapes: Shapes, o: CardOpts): string {
  const { svg, y: y0 } = heading(r.area.name, areaSubtitle(r))
  const { shown, more } = ownTerms(r, Math.floor((H - 96 - y0) / LINE) + 1)
  let y = y0
  const lines = shown.map(t => {
    const name = clip(t.person.name, TEXT_W * 0.6, 24, 600)
    const w = textWidth(name, 24, 600) + 14
    const soon = status(t, shownAt(r.area)) === 'upcoming'
    const title = shortTitle(t, r.area.id)
    const note = soon ? `${title}, from ${fmtDate(t.start_date!)}` : title
    const line = text(X, y, name, 24, { weight: 600 }) + text(X + w, y, clip(note, TEXT_W - w, 20), 20, { fill: soon ? ACCENT : MUTED })
    y += LINE
    return line
  })
  if (more) lines.push(text(X, y, `+ ${more} more`, 22, { fill: ACCENT, weight: 600 }))
  if (!shown.length) lines.push(text(X, y, 'Who represents it, and since when', 24, { fill: INK }))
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
  const project = projector(bounds(f), BOX)
  const d = counties.map(a => shapes.get(a.id)).filter((s): s is Shape => !!s).map(s => pathD(s, project)).join('')
  return frame([
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    `<path d="${d}" fill="${ACCENT}" fill-opacity="0.2" stroke="${ACCENT}" stroke-width="1.5" stroke-linejoin="round"/>`,
    svg,
  ].join(''), o)
}
