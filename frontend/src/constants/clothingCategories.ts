export const CLOTHING_PARENT_SLUGS = ['mens-clothing', 'womens-clothing', 'clothing'] as const

export const CLOTHING_GENDER_OPTIONS = [
  { label: "Men's Clothing", slug: 'mens-clothing' },
  { label: "Women's Clothing", slug: 'womens-clothing' },
  { label: 'All Clothing', slug: 'clothing' },
] as const

export const CLOTHING_SUBCATEGORIES_ALL = [
  'Pants & Trousers',
  'Jackets',
  'T-Shirts',
  'Shirts',
  'Hoodies & Sweatshirts',
  'Dresses & Kurtis',
] as const

export const CLOTHING_SUBCATEGORIES_MENS = [
  'Pants & Trousers',
  'Jackets',
  'T-Shirts',
  'Shirts',
  'Hoodies & Sweatshirts',
] as const

export const CLOTHING_SUBCATEGORIES_WOMENS = [
  'Pants & Trousers',
  'Jackets',
  'T-Shirts',
  'Shirts',
  'Hoodies & Sweatshirts',
  'Dresses & Kurtis',
] as const

export function isClothingSlug(slug?: string | null): boolean {
  const s = (slug || '').trim().toLowerCase()
  return s === 'mens-clothing' || s === 'womens-clothing' || s === 'clothing'
}

export function getSubcategoriesForDepartment(slug?: string | null): readonly string[] {
  const s = (slug || '').trim().toLowerCase()
  if (s === 'mens-clothing') return CLOTHING_SUBCATEGORIES_MENS
  if (s === 'womens-clothing') return CLOTHING_SUBCATEGORIES_WOMENS
  return CLOTHING_SUBCATEGORIES_ALL
}
