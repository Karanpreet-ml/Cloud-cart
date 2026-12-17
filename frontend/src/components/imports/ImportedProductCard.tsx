import React from 'react'
import {
  ExternalLink,
  Plus,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Calendar,
  Check,
  X,
  Trash2,
  Eye,
  ShieldCheck,
  Copy,
  Sparkles,
} from 'lucide-react'
import { Card } from '../ui/Card'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { formatCurrency } from '../../functionality/formatters'
import { ImportedProduct } from '../../types'

interface ImportedProductCardProps {
  product: ImportedProduct
  itemNumber?: number
  role?: 'admin' | 'merchant'
  mode?: 'ADMIN' | 'SELLER'
  onAdd?: (product: ImportedProduct) => void
  onAddProduct?: (product: ImportedProduct) => void
  onApprove?: (product: ImportedProduct) => void
  onReject?: (product: ImportedProduct) => void
  onDelete?: (product: ImportedProduct) => void
  onCategorize?: (product: ImportedProduct) => void
  onReview?: (product: ImportedProduct) => void
  isActionLoading?: boolean
}

export const ImportedProductCard: React.FC<ImportedProductCardProps> = ({
  product,
  itemNumber,
  role,
  mode,
  onAdd,
  onAddProduct,
  onApprove,
  onReject,
  onDelete,
  onReview,
  isActionLoading = false,
}) => {
  const effectiveRole: 'admin' | 'merchant' =
    role || (mode === 'SELLER' ? 'merchant' : 'admin')
  const handleAdd = onAdd || onAddProduct
  const isDuplicate = product.import_status === 'FLAGGED_DUPLICATE'
  const isApproved = product.import_status === 'APPROVED'
  const isRejected = product.import_status === 'REJECTED'
  const isAlreadyAdded = Boolean(product.already_added)

  const formattedDate = product.imported_at
    ? new Date(product.imported_at).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : new Date(product.created_at).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })

  const isFlipkart = (product.source_platform || '').toUpperCase() === 'FLIPKART'

  return (
    <Card className="flex flex-col h-full overflow-hidden border border-slate-200 dark:border-slate-800 hover:shadow-lg transition-all duration-200 bg-white dark:bg-slate-900 group">
      {/* 1. Top Badges & Image Container */}
      <div className="relative aspect-square w-full bg-slate-50 dark:bg-slate-800/50 flex items-center justify-center p-4 overflow-hidden border-b border-slate-100 dark:border-slate-800">
        <img
          src={product.image_url || '/assets/exact/prod_iphone_full.png'}
          alt={product.name}
          className="max-h-full max-w-full object-contain group-hover:scale-105 transition-transform duration-300"
          onError={(e) => {
            ;(e.target as HTMLImageElement).src = '/assets/exact/prod_iphone_full.png'
          }}
        />

        {/* Top-Left: Sequential Item Number & Marketplace Source Badge */}
        <div className="absolute top-3 left-3 flex flex-col gap-1.5 z-10">
          <div className="flex items-center gap-1.5">
            {typeof itemNumber === 'number' && (
              <span className="inline-flex items-center justify-center px-2 py-1 rounded-md text-[11px] font-black bg-slate-900 text-white shadow-xs tabular-nums">
                #{itemNumber}
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-black uppercase tracking-wider shadow-xs ${
                isFlipkart
                  ? 'bg-blue-600 text-white'
                  : 'bg-amber-500 text-slate-950'
              }`}
            >
              {product.source_platform || 'AMAZON'}
            </span>
          </div>
          {product.source_id && (
            <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-900/80 text-white backdrop-blur-xs">
              {product.source_id}
            </span>
          )}
        </div>

        {/* Top-Right: Duplicate / Review Status Badge */}
        <div className="absolute top-3 right-3 flex flex-col items-end gap-1.5 z-10">
          {isDuplicate && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800 shadow-xs animate-pulse">
              <AlertTriangle size={12} />
              Duplicate ({product.duplicate_score ? `${Number(product.duplicate_score).toFixed(0)}%` : 'Flagged'})
            </span>
          )}
          {isApproved && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-emerald-100 dark:bg-emerald-950/80 text-emerald-800 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800 shadow-xs">
              <ShieldCheck size={12} /> Approved
            </span>
          )}
          {isRejected && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-red-100 dark:bg-red-950/80 text-red-800 dark:text-red-300 border border-red-300 dark:border-red-800 shadow-xs">
              <X size={12} /> Rejected
            </span>
          )}
          {!isDuplicate && !isApproved && !isRejected && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-900 shadow-xs">
              {product.import_status === 'PENDING_REVIEW' ? 'Pending Review' : 'Active Import'}
            </span>
          )}
        </div>
      </div>

      {/* 2. Product Details */}
      <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
        <div className="space-y-2">
          {/* Category, Clothing Subcategory & Date Metadata */}
          <div className="flex items-start justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
              <span className="inline-flex items-center gap-1 font-semibold text-slate-700 dark:text-slate-200">
                <Layers size={13} className="text-[#EF233C] shrink-0" />
                <span className="truncate">{product.category_name || 'Category'}</span>
              </span>
              {product.subcategory && (
                <span className="inline-block px-1.5 py-0.5 rounded bg-red-50 dark:bg-red-950/40 text-[#EF233C] text-[10px] font-bold">
                  {product.subcategory}
                </span>
              )}
            </div>
            <span className="inline-flex items-center gap-1 text-[11px] shrink-0">
              <Calendar size={12} />
              {formattedDate}
            </span>
          </div>

          {/* Product Title */}
          <h3
            className="text-sm font-bold text-slate-900 dark:text-white line-clamp-2 leading-snug group-hover:text-[#EF233C] transition-colors"
            title={product.name}
          >
            {product.name}
          </h3>

          {/* Duplicate Warning Callout */}
          {isDuplicate && product.duplicate_reason && (
            <div className="p-2 rounded-lg bg-amber-50/80 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-[11px] text-amber-900 dark:text-amber-200 flex items-start gap-1.5 leading-tight">
              <AlertTriangle size={13} className="text-amber-600 shrink-0 mt-0.5" />
              <span>{product.duplicate_reason}</span>
            </div>
          )}

          {/* Pricing Row */}
          <div className="pt-1 flex items-baseline gap-2">
            <span className="text-lg font-black text-slate-900 dark:text-white">
              {formatCurrency(Number(product.price))}
            </span>
            {product.original_price && Number(product.original_price) > Number(product.price) && (
              <span className="text-xs line-through text-slate-400">
                {formatCurrency(Number(product.original_price))}
              </span>
            )}
            {product.brand && (
              <span className="ml-auto text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                {product.brand}
              </span>
            )}
          </div>
        </div>

        {/* 3. Action Buttons & External Link */}
        <div className="pt-3 border-t border-slate-100 dark:border-slate-800 space-y-2">
          {/* External Marketplace Link */}
          {product.source_url && (
            <a
              href={product.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-between w-full px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-600 dark:text-slate-400 hover:text-[#EF233C] hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
            >
              <span className="truncate pr-2">View on {product.source_platform || 'Amazon'}</span>
              <ExternalLink size={13} className="shrink-0" />
            </a>
          )}

          {/* Role-Specific Actions */}
          {effectiveRole === 'merchant' ? (
            /* SELLER DASHBOARD ACTION */
            <div>
              {isAlreadyAdded ? (
                <div className="w-full py-2 px-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-xs font-bold flex items-center justify-center gap-1.5">
                  <CheckCircle2 size={15} />
                  In Your Catalogue
                </div>
              ) : (
                <Button
                  onClick={() => handleAdd && handleAdd(product)}
                  disabled={isActionLoading || isRejected}
                  size="sm"
                  className="w-full bg-[#EF233C] hover:bg-[#D90429] text-white font-bold flex items-center justify-center gap-1.5 shadow-sm"
                >
                  <Plus size={15} />
                  Add to Store Catalogue
                </Button>
              )}
            </div>
          ) : (
            /* ADMIN DASHBOARD ACTIONS */
            <div className="space-y-2">
              <div className="grid grid-cols-2 gap-1.5">
                <Button
                  onClick={() => onApprove && onApprove(product)}
                  disabled={isActionLoading || isApproved}
                  size="sm"
                  variant="outline"
                  title="Approve and automatically detect category with AI"
                  className={`text-xs font-bold flex items-center justify-center gap-1 ${
                    isApproved
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-300'
                      : 'hover:bg-emerald-50 hover:text-emerald-700 hover:border-emerald-300'
                  }`}
                >
                  <Sparkles size={12} className={isApproved ? 'text-emerald-600' : 'text-amber-500'} />
                  {isApproved ? 'Approved' : 'Approve'}
                </Button>
                <Button
                  onClick={() => onReject && onReject(product)}
                  disabled={isActionLoading || isRejected}
                  size="sm"
                  variant="outline"
                  className={`text-xs font-bold flex items-center justify-center gap-1 ${
                    isRejected
                      ? 'bg-red-50 text-red-700 border-red-300'
                      : 'hover:bg-red-50 hover:text-red-700 hover:border-red-300'
                  }`}
                >
                  <X size={13} />
                  Reject
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-1.5">
                <Button
                  onClick={() => onReview && onReview(product)}
                  size="sm"
                  variant="ghost"
                  className="text-xs font-semibold text-slate-600 dark:text-slate-300 flex items-center justify-center gap-1"
                >
                  <Eye size={13} /> Review Details
                </Button>
                <Button
                  onClick={() => onDelete && onDelete(product)}
                  disabled={isActionLoading}
                  size="sm"
                  variant="ghost"
                  className="text-xs font-semibold text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40 flex items-center justify-center gap-1"
                >
                  <Trash2 size={13} /> Delete
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </Card>
  )
}
export default ImportedProductCard
