/**
 * Card layouts being tried out (shown side by side at `/cards`): `classic` as before; `faces`: photos beside two
 * columns of names; `inset`: the area close up with its parts, and where it is in a corner; `both`.
 */
export const VARIANTS = ['classic', 'faces', 'inset', 'both'] as const
export type Variant = typeof VARIANTS[number]
