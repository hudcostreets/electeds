/** Preview cards (1200×630 SVG): a locator map beside an area's officials, or one official's seats. */
import { shownAt } from '../areas'
import { KIND, STATE_DISTRICTS } from '../kinds'
import { fmtDate, officeTitle, personTitle, roleTitles, sortTerms, status, termDates } from '../terms'
import type { Area, AreaResponse, PersonResponse, Term } from '../types'
import { around, bounds, pathD, projector, rings, type Box, type Project, type Shape, type Shapes } from './shapes'
import type { Variant } from './variants'
import { ACCENT, BG, EDGE, H, INK, MUTED, PANEL, W, clip, r1, rect, text, textWidth, wrap } from './svg'

export interface CardOpts {
  site: string
  host: string
  variant?: Variant
  /** Person id → their photo, as a `data:` URL. */
  photos?: Map<string, string>
}

const faces = (o: CardOpts) => o.variant === 'faces' || o.variant === 'both'
const inset = (o: CardOpts) => o.variant === 'inset' || o.variant === 'both'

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

/** A part's name inside its parent's: "Ward E", not "Jersey City Ward E". */
const partName = (part: Pick<Area, 'name'>, whole: Pick<Area, 'name'>) => part.name.replace(`${whole.name} `, '')

const PAD = 16
const SMALL = { w: 150, h: 150 }

/** The share of `box` that `f` covers, sampled on a grid of 8×8 points. */
function cover(f: Shape, project: Project, box: Box): number {
  const polys = rings(f.geometry).map(r => r.map(project))
  let hit = 0
  for (let i = 0.5; i < 8; i++) {
    for (let j = 0.5; j < 8; j++) {
      const [x, y] = [box.x + box.w * i / 8, box.y + box.h * j / 8]
      let inside = false
      for (const ring of polys) {
        for (let a = 0, b = ring.length - 1; a < ring.length; b = a++) {
          const [[xa, ya], [xb, yb]] = [ring[a], ring[b]]
          if ((ya > y) !== (yb > y) && x < (xb - xa) * (y - ya) / (yb - ya) + xa) inside = !inside
        }
      }
      if (inside) hit++
    }
  }
  return hit / 64
}

/** The panel's corners, for the small map. */
const CORNERS: Box[] = [[0, 1], [0, 0], [1, 0], [1, 1]].map(([right, bottom]) => ({
  x: right ? MAP.x + MAP.w - PAD - SMALL.w : MAP.x + PAD,
  y: bottom ? MAP.y + MAP.h - PAD - SMALL.h : MAP.y + PAD,
  ...SMALL,
}))

/**
 * Where the close-up goes, and the small map: in the corner the area covers least; if it covers some of each, beside
 * it, bottom left: the close-up narrowed (if it is tall) or shortened to make room.
 */
function layout(f: Shape): { project: Project, small: Box } {
  const whole = projector(bounds(f), BOX)
  const [best] = CORNERS.map(c => ({ c, share: cover(f, whole, c) })).sort((a, b) => a.share - b.share)
  if (best.share < 0.03) return { project: whole, small: best.c }
  const side = SMALL.w + PAD
  const [w, s, e, n] = bounds(f)
  const tall = (n - s) / (e - w) > BOX.h / BOX.w
  const box = tall ? { ...BOX, x: BOX.x + side, w: BOX.w - side } : { ...BOX, h: BOX.h - SMALL.h - PAD }
  return { project: projector(bounds(f), box), small: CORNERS[0] }
}

/**
 * The area filling the panel, its `parts` (towns, wards) outlined within it and named where there's room; in a
 * corner, where it is in `parent` among `siblings`. Null if it has no outline.
 */
function closeUp(shapes: Shapes, area: Area, parts: Pick<Area, 'id' | 'name'>[], parent: Area | null, siblings: string[]): string | null {
  const f = shapes.get(area.id)
  if (!f) return null
  const { project, small: corner } = layout(f)
  const own = pathD(f, project)
  const drawn = parts.flatMap(a => {
    const s = shapes.get(a.id)
    return s && a.id !== area.id ? [{ a, s }] : []
  })
  const labels = drawn.flatMap(({ a, s }) => {
    const [w, south, e, n] = bounds(s)
    const [x0, y0] = project([w, n])
    const [x1, y1] = project([e, south])
    const name = partName(a, area)
    const size = [15, 12].find(z => x1 - x0 >= textWidth(name, z, 600) + 6 && y1 - y0 >= z * 1.6)
    if (!size) return []
    return [text((x0 + x1) / 2, (y0 + y1) / 2 + size / 3, name, size, { fill: INK, weight: 600, anchor: 'middle' })]
  })
  const out = [
    `<clipPath id="map">${rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14)}</clipPath>`,
    `<clipPath id="own"><path d="${own}"/></clipPath>`,
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    '<g clip-path="url(#map)">',
    `<path d="${own}" fill="${ACCENT}" fill-opacity="0.22"/>`,
    `<path d="${drawn.map(({ s }) => pathD(s, project)).join('')}" fill="none" stroke="${ACCENT}" stroke-opacity="0.7" stroke-width="1.25" stroke-linejoin="round" clip-path="url(#own)"/>`,
    `<path d="${own}" fill="none" stroke="${ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>`,
    ...labels,
    '</g>',
  ]
  const p = parent && shapes.get(parent.id)
  if (p) {
    const box = { x: corner.x + 8, y: corner.y + 8, w: corner.w - 16, h: corner.h - 16 }
    const small = projector(bounds(p), box)
    const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== area.id)
    out.push(
      `<rect x="${corner.x}" y="${corner.y}" width="${corner.w}" height="${corner.h}" rx="8" fill="${BG}" stroke="${EDGE}"/>`,
      `<path d="${pathD(p, small)}" fill="#27313a" stroke="#6b7883" stroke-width="1" stroke-linejoin="round"/>`,
      `<path d="${others.map(s => pathD(s, small)).join('')}" fill="none" stroke="${EDGE}" stroke-width="0.75" stroke-linejoin="round"/>`,
      `<path d="${pathD(f, small)}" fill="${ACCENT}" stroke="${ACCENT}" stroke-width="1" stroke-linejoin="round"/>`,
    )
  }
  return out.join('')
}

/** A photo in a circle, or their initials. */
function avatar(id: string, name: string, cx: number, cy: number, r: number, photos: Map<string, string> | undefined, n: number): string {
  const photo = photos?.get(id)
  if (!photo) {
    const initials = name.replace(/"[^"]*"|\b(Jr|Sr|II|III|IV)\b\.?/g, '').split(/\s+/).filter(w => /^\p{Lu}/u.test(w))
    const letters = `${initials[0]?.[0] ?? ''}${initials.at(-1)?.[0] ?? ''}`
    return `<circle cx="${r1(cx)}" cy="${r1(cy)}" r="${r}" fill="${EDGE}"/>` + text(cx, cy + r * 0.3, letters, r * 0.8, { fill: INK, weight: 600, anchor: 'middle' })
  }
  // Photos are 4 wide to 5 high, the face in the top square.
  return `<clipPath id="av${n}"><circle cx="${r1(cx)}" cy="${r1(cy)}" r="${r}"/></clipPath>`
    + `<image href="${photo}" x="${r1(cx - r)}" y="${r1(cy - r)}" width="${2 * r}" height="${2.5 * r}" clip-path="url(#av${n})" preserveAspectRatio="xMidYMin slice"/>`
}

/** A photo filling the map's panel, cropped from the top. */
function portrait(photo: string): string {
  return [
    `<clipPath id="map">${rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14)}</clipPath>`,
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    `<image href="${photo}" x="${MAP.x}" y="${MAP.y}" width="${MAP.w}" height="${MAP.h}" clip-path="url(#map)" preserveAspectRatio="xMidYMin slice"/>`,
  ].join('')
}

/** Where `area` is within `parent`, small, in the panel's corner (over a portrait). */
function corner(shapes: Shapes, area: Area, parent: Area | null, siblings: string[]): string {
  const f = shapes.get(area.id)
  const p = parent && shapes.get(parent.id)
  if (!f || !p) return ''
  const x = MAP.x + PAD
  const y = MAP.y + MAP.h - PAD - SMALL.h
  const box = { x: x + 8, y: y + 8, w: SMALL.w - 16, h: SMALL.h - 16 }
  const project = projector(STATE_DISTRICTS.includes(area.kind) ? around(bounds(f), bounds(p), 0.3, box) : bounds(p), box)
  const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== area.id)
  return [
    `<clipPath id="corner"><rect x="${x}" y="${y}" width="${SMALL.w}" height="${SMALL.h}" rx="8"/></clipPath>`,
    `<rect x="${x}" y="${y}" width="${SMALL.w}" height="${SMALL.h}" rx="8" fill="${BG}" fill-opacity="0.9" stroke="${EDGE}"/>`,
    '<g clip-path="url(#corner)">',
    `<path d="${pathD(p, project)}" fill="#27313a" stroke="#6b7883" stroke-width="1" stroke-linejoin="round"/>`,
    `<path d="${others.map(s => pathD(s, project)).join('')}" fill="none" stroke="${EDGE}" stroke-width="0.75" stroke-linejoin="round"/>`,
    `<path d="${pathD(f, project)}" fill="${ACCENT}" stroke="${ACCENT}" stroke-width="1" stroke-linejoin="round"/>`,
    '</g>',
  ].join('')
}

const ROW = 50
const AVATAR = 20

/** Two columns, down then across, of photo, name and short title. */
function faceList(terms: Term[], here: string, at: string, y0: number, o: CardOpts): string {
  const colW = TEXT_W / 2
  const rows = Math.ceil(terms.length / 2)
  return terms.map((t, i) => {
    const col = Math.floor(i / rows)
    const cx = X + col * colW + AVATAR
    const cy = y0 + (i % rows) * ROW
    const tx = cx + AVATAR + 12
    const w = colW - (tx - X - col * colW) - 12
    const soon = status(t, at) === 'upcoming'
    const title = shortTitle(t, here)
    return avatar(t.person.id, t.person.name, cx, cy, AVATAR, o.photos, i)
      + text(tx, cy - 3, clip(t.person.name, w, 19, 600), 19, { weight: 600 })
      + text(tx, cy + 17, clip(soon ? `${title}, from ${fmtDate(t.start_date!)}` : title, w, 15), 15, { fill: soon ? ACCENT : MUTED })
  }).join('')
}

/** How many `faceList` fits from `y`. */
export const faceRoom = (y: number) => 2 * Math.floor((H - 84 - y) / ROW)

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

/** What `inset` outlines within an area: a county's towns, a town's wards, a district's towns, the state's counties. */
export function parts(r: AreaResponse): Pick<Area, 'id' | 'name'>[] {
  const kids = (kind: string) => r.children.filter(c => c.kind === kind && !c.end_date)
  if (r.area.kind === 'state') return kids('county')
  if (r.area.kind === 'county') return kids('muni').length ? kids('muni') : kids('commissioner_district')
  if (r.area.kind === 'muni') return kids('ward')
  return r.overlaps.filter(o => o.kind === 'muni' && !o.end_date)
}

/** The map panel, as the variant has it. */
function areaMap(r: AreaResponse, siblings: Area[], shapes: Shapes, o: CardOpts): string {
  if (!inset(o)) return locator(shapes, r, siblings)
  const parent = r.ancestors.at(-1) ?? null
  return closeUp(shapes, r.area, parts(r), parent, siblings.map(a => a.id)) ?? locator(shapes, r, siblings)
}

export function areaCard(r: AreaResponse, siblings: Area[], shapes: Shapes, o: CardOpts): string {
  const { svg, y: y0 } = heading(r.area.name, areaSubtitle(r))
  if (faces(o)) {
    const room = faceRoom(y0 + 6)
    const { shown, more } = ownTerms(r, room)
    const list = faceList(shown, r.area.id, shownAt(r.area), y0 + 6, o)
    const tail = more ? text(X + TEXT_W, H - 44, `+ ${more} more`, 20, { fill: ACCENT, weight: 600, anchor: 'end' }) : ''
    return frame(areaMap(r, siblings, shapes, o) + svg + list + tail, o)
  }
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
  return frame(areaMap(r, siblings, shapes, o) + svg + lines.join(''), o)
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
  const photo = faces(o) ? o.photos?.get(p.person.id) : undefined
  const panel = photo
    ? portrait(photo) + corner(shapes, seat.area, seat.ancestors.at(-1) ?? null, siblings.map(a => a.id))
    : areaMap(seat, siblings, shapes, o)
  return frame(panel + svg + lines.join(''), o)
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
