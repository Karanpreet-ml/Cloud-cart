import React from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from './Button'

export interface PaginationControlsProps {
  currentPage: number
  totalPages: number
  totalItems: number
  pageSize: number
  itemLabel?: string
  loading?: boolean
  onPageChange: (page: number) => void
}

function buildPageNumbers(current: number, total: number): Array<number | 'ellipsis'> {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }

  const pages: Array<number | 'ellipsis'> = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)

  if (start > 2) pages.push('ellipsis')
  for (let p = start; p <= end; p++) pages.push(p)
  if (end < total - 1) pages.push('ellipsis')
  pages.push(total)

  return pages
}

export const PaginationControls: React.FC<PaginationControlsProps> = ({
  currentPage,
  totalPages,
  totalItems,
  pageSize,
  itemLabel = 'items',
  loading = false,
  onPageChange,
}) => {
  if (totalItems <= 0) return null

  const safeTotalPages = Math.max(1, totalPages)
  const startItem = (currentPage - 1) * pageSize + 1
  const endItem = Math.min(currentPage * pageSize, totalItems)
  const pageTokens = buildPageNumbers(currentPage, safeTotalPages)

  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
      <div className="text-xs text-slate-600 dark:text-slate-400 font-medium">
        Showing{' '}
        <span className="font-bold text-slate-900 dark:text-white">
          {startItem}–{endItem}
        </span>{' '}
        of{' '}
        <span className="font-bold text-slate-900 dark:text-white">{totalItems}</span>{' '}
        {itemLabel} •{' '}
        <span className="font-bold text-slate-900 dark:text-white">
          Page {currentPage}
        </span>{' '}
        of{' '}
        <span className="font-bold text-slate-900 dark:text-white">
          {safeTotalPages}
        </span>
      </div>

      <nav aria-label="Pagination" className="flex flex-wrap items-center gap-1.5">
        <Button
          onClick={() => onPageChange(Math.max(1, currentPage - 1))}
          disabled={currentPage <= 1 || loading}
          variant="outline"
          size="sm"
          className="inline-flex items-center gap-1 text-xs font-bold"
        >
          <ChevronLeft size={14} />
          <span>Previous</span>
        </Button>

        <div className="flex items-center gap-1">
          {pageTokens.map((token, idx) =>
            token === 'ellipsis' ? (
              <span
                key={`ellipsis-${idx}`}
                className="px-2 text-xs font-bold text-slate-400 select-none"
              >
                …
              </span>
            ) : (
              <button
                key={token}
                type="button"
                disabled={loading}
                onClick={() => onPageChange(token)}
                aria-current={token === currentPage ? 'page' : undefined}
                className={`min-w-[32px] h-8 px-2.5 rounded-lg text-xs font-bold transition-all ${
                  token === currentPage
                    ? 'bg-[#EF233C] text-white shadow-sm'
                    : 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:border-[#EF233C]/50 hover:text-[#EF233C]'
                }`}
              >
                {token}
              </button>
            )
          )}
        </div>

        <Button
          onClick={() => onPageChange(Math.min(safeTotalPages, currentPage + 1))}
          disabled={currentPage >= safeTotalPages || loading}
          variant="outline"
          size="sm"
          className="inline-flex items-center gap-1 text-xs font-bold"
        >
          <span>Next</span>
          <ChevronRight size={14} />
        </Button>
      </nav>
    </div>
  )
}

export default PaginationControls
