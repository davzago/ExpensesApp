import { useEffect, useState } from 'react'
import { request } from '../api'
import './Expenses.css'

const TAGS = ['Food', 'Transport', 'Entertainment', 'Health', 'Education', 'Utilities', 'Shopping', 'Other']
const money = new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' })

function newForm() {
  const now = new Date()
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  return { title: '', category: TAGS[0], amount: '', occurred_at: local, description: '' }
}

export default function Expenses() {
  const [expenses, setExpenses] = useState(null)
  const [expandedId, setExpandedId] = useState(null)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(newForm)
  const [period, setPeriod] = useState('month')
  const [date, setDate] = useState(() => newForm().occurred_at)
  const [summary, setSummary] = useState(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState('')
  const [summaryError, setSummaryError] = useState(null)
  const [busy, setBusy] = useState(false)
  const summaryKey = `${period}:${date}:${revision}`

  useEffect(() => {
    const controller = new AbortController()
    request('/expenses', { signal: controller.signal })
      .then((data) => { setExpenses(data); setLoadError('') })
      .catch((err) => { if (err.name !== 'AbortError') setLoadError(err.message) })
    return () => controller.abort()
  }, [revision])

  useEffect(() => {
    if (!date) return
    const controller = new AbortController()
    request(`/expenses/total?${new URLSearchParams({ period, date })}`, { signal: controller.signal })
      .then((data) => setSummary({ key: summaryKey, data }))
      .catch((err) => {
        if (err.name !== 'AbortError') setSummaryError({ key: summaryKey, message: err.message })
      })
    return () => controller.abort()
  }, [period, date, revision, summaryKey])

  const handleChange = (event) => {
    setForm((previous) => ({ ...previous, [event.target.name]: event.target.value }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await request('/expenses', { method: 'POST', body: JSON.stringify(form) })
      setForm(newForm())
      setShowForm(false)
      setRevision((value) => value + 1)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const removeExpense = async (expense) => {
    if (!window.confirm(`Remove "${expense.title}"?`)) return
    setBusy(true)
    setError('')
    try {
      await request(`/expenses/${expense.id}`, { method: 'DELETE' })
      setExpenses((previous) => previous.filter((item) => item.id !== expense.id))
      setRevision((value) => value + 1)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const total = summary?.key === summaryKey ? summary.data : null

  return (
    <div className="page expenses-page">
      <h1>Expenses</h1>
      <p>Track and manage your expenses here.</p>

      <section className="expense-summary" aria-label="Expense totals">
        <div className="summary-controls">
          <label>Period
            <select value={period} onChange={(event) => setPeriod(event.target.value)}>
              <option value="week">Week</option>
              <option value="month">Month</option>
              <option value="year">Year</option>
            </select>
          </label>
          <label>Date within period
            <input type="date" value={date} required onChange={(event) => setDate(event.target.value)} />
          </label>
        </div>
        <div aria-live="polite">
          {!date ? <p>Select a date to view totals.</p> : total ? <>
            <strong className="summary-total">{money.format(total.total)}</strong>
            <p>{total.start_date} to {total.end_date} · {total.count} expense{total.count === 1 ? '' : 's'}</p>
          </> : summaryError?.key === summaryKey
            ? <p role="alert">{summaryError.message}</p> : <p>Loading total...</p>}
        </div>
        <small>Calendar periods. Weeks run Monday to Sunday. All amounts are in EUR.</small>
      </section>

      <div className="expenses-toolbar">
        <button className="add-btn" disabled={busy} onClick={() => setShowForm((value) => !value)}>
          {showForm ? 'Cancel' : '+ Add Expense'}
        </button>
        <button className="refresh-btn" disabled={busy} onClick={() => setRevision((value) => value + 1)}>Refresh</button>
      </div>
      {error && <p role="alert" className="expense-error">{error}</p>}
      {loadError && <p role="alert" className="expense-error">Could not load expenses: {loadError} Use Refresh to retry.</p>}

      {showForm && (
        <form className="expense-form" onSubmit={handleSubmit}>
          <input name="title" aria-label="Title" placeholder="Title" maxLength={120} value={form.title} onChange={handleChange} required />
          <select name="category" aria-label="Category" value={form.category} onChange={handleChange}>
            {TAGS.map((tag) => <option key={tag} value={tag}>{tag}</option>)}
          </select>
          <input name="occurred_at" aria-label="Expense date" type="date" value={form.occurred_at} onChange={handleChange} required />
          <input name="amount" aria-label="Amount in EUR" type="number" step="0.01" min="0.01" max="9999999999.99" placeholder="0.00" value={form.amount} onChange={handleChange} required />
          <textarea name="description" aria-label="Description" placeholder="Description (optional)" maxLength={2000} value={form.description} onChange={handleChange} rows={2} />
          <button type="submit" className="submit-btn" disabled={busy}>{busy ? 'Saving...' : 'Save'}</button>
        </form>
      )}

      {expenses === null && !loadError && <p role="status">Loading expenses...</p>}
      {expenses?.length === 0 && <p>No expenses yet. Add your first expense above.</p>}
      {expenses?.length > 0 && <div className="expenses-table-wrap"><table className="expenses-table">
        <caption>All expenses, newest first. Select a title to see details.</caption>
        <thead><tr><th>Title</th><th>Tag</th><th>Value</th><th>Actions</th></tr></thead>
        <tbody>
          {expenses.flatMap((expense) => [
            <tr key={expense.id} className="expense-row">
              <td className="expense-title"><button className="details-btn" aria-expanded={expandedId === expense.id} onClick={() => setExpandedId((id) => id === expense.id ? null : expense.id)}>{expense.title}</button></td>
              <td><span className="expense-tag">{expense.category}</span></td>
              <td className="expense-value">{money.format(expense.amount)}</td>
              <td><button className="remove-btn" aria-label={`Remove ${expense.title}`} disabled={busy} onClick={() => removeExpense(expense)}>Remove</button></td>
            </tr>,
            expandedId === expense.id ? <tr key={`desc-${expense.id}`} className="expense-description">
              <td colSpan={4}><div className="desc-inner"><span className="desc-text">{expense.description || 'No description.'}</span><time className="desc-date" dateTime={expense.occurred_at}>{expense.occurred_at}</time></div></td>
            </tr> : null,
          ])}
        </tbody>
      </table></div>}
    </div>
  )
}
