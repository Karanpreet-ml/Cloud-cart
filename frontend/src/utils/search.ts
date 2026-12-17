import { Product } from '../types'

/**
 * Smart keyword & space-insensitive product search matcher.
 * Matches across product name, brand, category, and description.
 * Handles queries like "i phone" -> "iPhone 16 Pro", "macbook air" -> "MacBook Air M2", etc.
 */
export function matchesSearchQuery(product: Product, rawQuery: string): boolean {
  const q = (rawQuery || '').trim().toLowerCase()
  if (!q) return true

  const rawCat: any = (product as any).category
  const catText =
    typeof rawCat === 'string'
      ? rawCat
      : rawCat?.name || rawCat?.slug || ''

  const fullText = [
    product.name || '',
    product.brand || '',
    catText,
    product.description || '',
  ]
    .join(' ')
    .toLowerCase()

  // 1. Direct substring match
  if (fullText.includes(q)) return true

  // 2. Space-stripped compact match (e.g. "i phone" -> "iphone" matches "iPhone 16 Pro")
  const compactQuery = q.replace(/\s+/g, '')
  const compactText = fullText.replace(/\s+/g, '')
  if (compactQuery.length >= 2 && compactText.includes(compactQuery)) return true

  // 3. Multi-token match (all space-separated keywords appear anywhere in product text)
  const tokens = q.split(/\s+/).filter(Boolean)
  if (tokens.length > 1 && tokens.every((tok) => fullText.includes(tok))) return true

  return false
}
