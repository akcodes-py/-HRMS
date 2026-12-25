import { useCallback, useEffect, useRef, useState } from 'react'
import { policyApi } from '../api/policyApi'
import { errorMessage } from '../api/axios'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Badge,
  EmptyState,
  Field,
  LoadingRows,
  Modal,
  PageHeader,
  Spinner,
} from '../components/ui'
import { classNames, formatDate } from '../lib/format'

const MAX_BYTES = 5 * 1024 * 1024
const ROLE_OPTIONS = ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN']

export default function Policies() {
  const toast = useToast()
  const fileInputRef = useRef(null)

  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [file, setFile] = useState(null)
  const [allowedRoles, setAllowedRoles] = useState([])
  const [uploading, setUploading] = useState(false)
  const [formError, setFormError] = useState('')

  const [reindexingId, setReindexingId] = useState(null)
  const [deletingDoc, setDeletingDoc] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await policyApi.list()
      setDocuments(Array.isArray(data) ? data : data?.results || [])
    } catch (err) {
      setError(errorMessage(err, 'Unable to load policy documents.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const toggleRole = (role) => {
    setAllowedRoles((current) =>
      current.includes(role) ? current.filter((item) => item !== role) : [...current, role],
    )
  }

  const onFileChange = (event) => {
    const picked = event.target.files?.[0] || null
    setFormError('')
    if (picked && picked.size > MAX_BYTES) {
      setFormError('Policy files must be 5 MB or smaller.')
      event.target.value = ''
      setFile(null)
      return
    }
    setFile(picked)
  }

  const resetForm = () => {
    setTitle('')
    setContent('')
    setFile(null)
    setAllowedRoles([])
    setFormError('')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const handleUpload = async (event) => {
    event.preventDefault()
    setFormError('')
    if (!file && !content.trim()) {
      setFormError('Upload a PDF, Markdown, or text file (≤5 MB), or paste policy content.')
      return
    }
    if (file && file.size > MAX_BYTES) {
      setFormError('Policy files must be 5 MB or smaller.')
      return
    }
    setUploading(true)
    try {
      const formData = new FormData()
      if (title.trim()) formData.append('title', title.trim())
      if (allowedRoles.length > 0) formData.append('allowed_roles', allowedRoles.join(','))
      if (file) {
        formData.append('file', file)
      } else {
        formData.append('content', content.trim())
      }
      const res = await policyApi.upload(formData)
      toast.success(`Policy uploaded (${res.chunks_created ?? 0} chunks indexed).`)
      resetForm()
      load()
    } catch (err) {
      setFormError(errorMessage(err, 'Could not upload the policy document.'))
    } finally {
      setUploading(false)
    }
  }

  const handleReindex = async (doc) => {
    setReindexingId(doc.id)
    try {
      const res = await policyApi.reindex(doc.id)
      toast.success(`Reindexed ${res.chunks_reindexed ?? 0} chunk(s) for ${doc.title}.`)
      load()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not reindex this policy document.'))
    } finally {
      setReindexingId(null)
    }
  }

  const confirmDelete = async () => {
    if (!deletingDoc) return
    setDeleting(true)
    try {
      await policyApi.remove(deletingDoc.id)
      toast.success(`Deleted ${deletingDoc.title}.`)
      setDeletingDoc(null)
      load()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not delete this policy document.'))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policies"
        description="Upload HR policy documents for Natt AI retrieval, manage role visibility, reindex embeddings, or remove outdated docs."
        actions={
          <button type="button" className="btn-secondary" onClick={load}>
            <Icon name="refresh" className="h-4 w-4" /> Refresh
          </button>
        }
      />

      <section className="card no-lift p-5">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Upload policy document</h2>
        <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
          Accepts PDF, Markdown (.md), or text (.txt) up to 5 MB — or paste the policy text directly.
        </p>

        {formError && (
          <div className="mt-4">
            <Alert tone="rose">{formError}</Alert>
          </div>
        )}

        <form onSubmit={handleUpload} className="mt-4 space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="Title" hint="Optional — defaults to the filename">
              <input
                type="text"
                className="input"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="e.g. Leave & Holiday Policy 2026"
                maxLength={200}
              />
            </Field>
            <Field label="Policy file" hint="PDF, MD, or TXT · max 5 MB">
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.md,.txt,application/pdf,text/markdown,text/plain"
                onChange={onFileChange}
                className="input py-1.5 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-indigo-700 hover:file:bg-indigo-100 dark:file:bg-indigo-500/15 dark:file:text-indigo-300"
              />
            </Field>
          </div>

          <Field label="Or paste policy content" hint={file ? 'Clear the selected file to upload pasted text instead.' : 'Plain text or Markdown'}>
            <textarea
              className="input min-h-[112px] resize-y"
              value={content}
              onChange={(event) => setContent(event.target.value)}
              placeholder="Paste the full text of the policy document…"
              disabled={Boolean(file)}
            />
          </Field>

          <Field label="Allowed roles" hint="Leave empty to allow all roles in this tenant.">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Allowed roles">
              {ROLE_OPTIONS.map((role) => {
                const active = allowedRoles.includes(role)
                return (
                  <button
                    key={role}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleRole(role)}
                    className={classNames(
                      'rounded-full px-3 py-1 text-xs font-semibold ring-1 transition-all duration-150',
                      active
                        ? 'bg-indigo-600 text-white ring-indigo-600 dark:bg-indigo-500 dark:ring-indigo-500'
                        : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-700 dark:hover:bg-zinc-800',
                    )}
                  >
                    {role}
                  </button>
                )
              })}
            </div>
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <button type="submit" className="btn-primary" disabled={uploading}>
              {uploading ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="upload" className="h-4 w-4" />}
              {uploading ? 'Uploading & indexing…' : 'Upload policy'}
            </button>
            {(title || content || file || allowedRoles.length > 0) && (
              <button type="button" className="btn-secondary" onClick={resetForm} disabled={uploading}>
                Clear
              </button>
            )}
          </div>
        </form>
      </section>

      <section className="card overflow-hidden">
        <div className="card-header">
          <div className="flex items-center gap-2">
            <p className="card-title">Policy documents</p>
            <Badge tone="indigo">{documents.length}</Badge>
          </div>
        </div>

        {error && (
          <div className="flex flex-wrap items-center justify-between gap-3 p-4">
            <Alert tone="rose">{error}</Alert>
            <button type="button" className="btn-secondary btn-sm" onClick={load}>
              <Icon name="refresh" className="h-4 w-4" /> Retry
            </button>
          </div>
        )}

        {loading ? (
          <LoadingRows rows={5} cols={5} />
        ) : !error && documents.length === 0 ? (
          <EmptyState
            icon="file"
            title="No policy documents yet"
            description="Upload a PDF, Markdown, or text policy above so Natt AI can cite it accurately."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="bg-slate-50/80 dark:bg-zinc-800/60">
                <tr>
                  <th className="th">Title</th>
                  <th className="th">File</th>
                  <th className="th">Chunks</th>
                  <th className="th">Allowed roles</th>
                  <th className="th">Uploaded</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr key={doc.id} className="table-row">
                    <td className="td font-medium text-slate-800 dark:text-zinc-100">{doc.title}</td>
                    <td className="td font-mono text-xs text-slate-500 dark:text-zinc-400">
                      {doc.filename || 'Pasted text'}
                    </td>
                    <td className="td tabular-nums font-semibold">{doc.chunk_count ?? 0}</td>
                    <td className="td">
                      {doc.allowed_roles?.length ? (
                        <div className="flex flex-wrap gap-1">
                          {doc.allowed_roles.map((role) => (
                            <Badge key={role} tone="slate">{role}</Badge>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">All roles</span>
                      )}
                    </td>
                    <td className="td whitespace-nowrap text-xs text-slate-500 dark:text-zinc-400">
                      {formatDate(doc.uploaded_at)}
                    </td>
                    <td className="td">
                      <div className="flex justify-end gap-1.5">
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          onClick={() => handleReindex(doc)}
                          disabled={reindexingId === doc.id}
                          aria-label={`Reindex ${doc.title}`}
                        >
                          {reindexingId === doc.id ? (
                            <Spinner className="h-3.5 w-3.5" />
                          ) : (
                            <Icon name="refresh" className="h-3.5 w-3.5" />
                          )}
                          Reindex
                        </button>
                        <button
                          type="button"
                          className="btn-danger btn-sm"
                          onClick={() => setDeletingDoc(doc)}
                          aria-label={`Delete ${doc.title}`}
                        >
                          <Icon name="trash" className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Modal
        open={Boolean(deletingDoc)}
        onClose={() => setDeletingDoc(null)}
        title="Delete policy document?"
        description={
          deletingDoc
            ? `This permanently removes "${deletingDoc.title}" and all ${deletingDoc.chunk_count ?? 0} indexed chunk(s).`
            : ''
        }
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setDeletingDoc(null)} disabled={deleting}>
              Cancel
            </button>
            <button type="button" className="btn-danger" onClick={confirmDelete} disabled={deleting}>
              {deleting && <Spinner className="h-4 w-4 text-white" />} Delete
            </button>
          </>
        }
      >
        <p className="text-sm text-slate-600 dark:text-zinc-300">
          Natt AI will immediately stop citing this document in future answers.
        </p>
      </Modal>
    </div>
  )
}
