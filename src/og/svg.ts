/**
 * SVG primitives for the OG cards (string building; resvg rasterizes in
 * `render.ts`). Inter is the only face (`/_fonts/`); text is measured with its
 * advance widths (`inter-widths.ts`), ignoring kerning.
 */
import { INTER_WIDTHS } from './inter-widths'

export const W = 1200
export const H = 630

export const BG = '#12161a'
export const PANEL = '#1a2026'
export const INK = '#e3e7ea'
export const MUTED = '#97a3ad'
export const ACCENT = '#4fc3b0'
export const EDGE = '#46525d'

export type Weight = 400 | 600

/** For a character the table lacks: about a capital's width. */
const WIDE = 0.7

export const r1 = (n: number): number => Math.round(n * 10) / 10

export function esc(s: string): string {
    return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

export function textWidth(s: string, size: number, weight: Weight = 400): number {
    const ws = INTER_WIDTHS[weight]
    let em = 0
    for (const ch of s) em += ws[ch] ?? WIDE
    return em * size
}

/** `s`, cut with an ellipsis to fit `px`. */
export function clip(s: string, px: number, size: number, weight: Weight = 400): string {
    if (textWidth(s, size, weight) <= px) return s
    const chars = [...s]
    while (chars.length && textWidth(`${chars.join('').trimEnd()}…`, size, weight) > px) chars.pop()
    return `${chars.join('').trimEnd()}…`
}

/** Greedy word wrap into at most `maxLines` lines of `px`; the last line takes
 *  the rest, clipped with an ellipsis. */
export function wrap(s: string, px: number, size: number, weight: Weight, maxLines: number): string[] {
    const lines: string[] = []
    let cur = ''
    for (const word of s.split(/\s+/).filter(Boolean)) {
        const next = cur ? `${cur} ${word}` : word
        if (!cur || lines.length === maxLines - 1 || textWidth(next, size, weight) <= px) {
            cur = next
        } else {
            lines.push(cur)
            cur = word
        }
    }
    if (cur) lines.push(clip(cur, px, size, weight))
    return lines
}

export interface TextOpts {
    fill?: string
    weight?: Weight
    anchor?: 'start' | 'middle' | 'end'
    /** An outline behind the letters, in this color, to read over a map. */
    halo?: string
}

export function text(x: number, y: number, s: string, size: number, { fill = INK, weight = 400, anchor = 'start', halo }: TextOpts = {}): string {
    const outline = halo ? ` stroke="${halo}" stroke-width="${r1(size / 4)}" stroke-linejoin="round" paint-order="stroke"` : ''
    return `<text x="${r1(x)}" y="${r1(y)}" font-family="Inter" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}"${outline}>${esc(s)}</text>`
}

export function rect(x: number, y: number, w: number, h: number, fill: string, rx = 0): string {
    return `<rect x="${r1(x)}" y="${r1(y)}" width="${r1(w)}" height="${r1(h)}" rx="${rx}" fill="${fill}"/>`
}
