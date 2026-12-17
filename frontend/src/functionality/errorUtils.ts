/**
 * Unified API Error Extraction Utility for CloudCart Frontend.
 * Extracts clean, human-readable error messages from FastAPI and Axios error structures.
 * Prevents technical raw errors like "Request failed with status code 422" from leaking to the UI.
 */
export const extractApiErrorMessage = (err: any, fallback: string = 'An unexpected error occurred. Please try again.'): string => {
  if (!err) return fallback

  const data = err.response?.data

  // 1. Check custom CloudCart error response format: { error: { message, details: [...] } }
  if (data?.error) {
    if (Array.isArray(data.error.details) && data.error.details.length > 0) {
      return data.error.details
        .map((d: any) => {
          const field = d.field && d.field !== 'body' ? `${d.field}: ` : ''
          let msg = d.message || 'Invalid value'
          if (msg.startsWith('Value error, ')) {
            msg = msg.replace('Value error, ', '')
          }
          return `${field}${msg}`
        })
        .join(', ')
    }
    if (typeof data.error.message === 'string' && data.error.message.trim()) {
      return data.error.message
    }
  }

  // 2. Check standard FastAPI detail: string or array of validation errors
  if (typeof data?.detail === 'string' && data.detail.trim()) {
    let detail = data.detail
    if (detail.startsWith('Value error, ')) {
      detail = detail.replace('Value error, ', '')
    }
    return detail
  }

  if (Array.isArray(data?.detail) && data.detail.length > 0) {
    return data.detail
      .map((d: any) => {
        const fieldName = Array.isArray(d.loc) ? d.loc.filter((part: any) => part !== 'body').join('.') : 'Field'
        let msg = d.msg || 'Invalid value'
        if (msg.startsWith('Value error, ')) {
          msg = msg.replace('Value error, ', '')
        }
        return `${fieldName ? fieldName + ': ' : ''}${msg}`
      })
      .join(', ')
  }

  // 3. Check general message field
  if (typeof data?.message === 'string' && data.message.trim()) {
    return data.message
  }

  // 4. Check axios error message (ignore generic status code messages)
  if (typeof err.message === 'string' && err.message.trim()) {
    const isGenericHttpCode = /^Request failed with status code \d+$/i.test(err.message.trim())
    if (!isGenericHttpCode && !err.message.includes('422') && !err.message.includes('400')) {
      return err.message
    }
  }

  return fallback
}
