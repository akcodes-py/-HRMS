import { useCallback, useEffect, useMemo, useState } from 'react'
import { jobApi } from '../api/auditApi'
import { departmentApi } from '../api/employeeApi'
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
  Pagination,
  Spinner,
  StatCard,
  statusTone,
  Tabs,
} from '../components/ui'
import { currency, formatDate, titleCase, todayISO } from '../lib/format'

const STAGES = ['APPLIED', 'SCREENING', 'INTERVIEW', 'OFFER', 'HIRED', 'REJECTED']
const EMPLOYMENT_TYPES = ['FULL_TIME', 'PART_TIME', 'CONTRACT', 'INTERN']

const emptyJob = {
  title: '',
  department: '',
  location: '',
  employment_type: 'FULL_TIME',
  experience_min: 0,
  experience_max: 0,
  salary_min: '',
  salary_max: '',
  openings: 1,
  status: 'OPEN',
  closing_date: '',
  description: '',
  requirements: '',
}

export default function Recruitment() {
  const toast = useToast()
  const [tab, setTab] = useState('jobs')

  const [jobs, setJobs] = useState([])
  const [jobsMeta, setJobsMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [jobsPage, setJobsPage] = useState(1)
  const [jobsLoading, setJobsLoading] = useState(true)

  const [applications, setApplications] = useState([])
  const [appsMeta, setAppsMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [appsPage, setAppsPage] = useState(1)
  const [appsLoading, setAppsLoading] = useState(true)
  const [filters, setFilters] = useState({ stage: '', job: '' })

  const [departments, setDepartments] = useState([])
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')

  const [jobOpen, setJobOpen] = useState(false)
  const [jobForm, setJobForm] = useState(emptyJob)
  const [editingJob, setEditingJob] = useState(null)
  const [saving, setSaving] = useState(false)

  const [candidateOpen, setCandidateOpen] = useState(false)
  const [candidateForm, setCandidateForm] = useState({
    job: '',
    candidate_name: '',
    email: '',
    phone: '',
    resume_url: '',
    source: 'Website',
    notes: '',
  })

  const loadJobs = useCallback(async () => {
    setJobsLoading(true)
    try {
      const data = await jobApi.list({ page: jobsPage, page_size: 9 })
      setJobs(data.results || [])
      setJobsMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
    } catch (err) {
      setError(errorMessage(err, 'Unable to load job postings.'))
    } finally {
      setJobsLoading(false)
    }
  }, [jobsPage])

  const loadApplications = useCallback(async () => {
    setAppsLoading(true)
    try {
      const params = { page: appsPage, page_size: 10 }
      if (filters.stage) params.stage = filters.stage
      if (filters.job) params.job = filters.job
      const data = await jobApi.applications(params)
      setApplications(data.results || [])
      setAppsMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
    } catch (err) {
      setError(errorMessage(err, 'Unable to load applications.'))
    } finally {
      setAppsLoading(false)
    }
  }, [appsPage, filters])

  useEffect(() => {
    loadJobs()
    departmentApi.list({ page_size: 100 }).then(setDepartments).catch(() => {})
    jobApi.stats().then(setStats).catch(() => {})
  }, [loadJobs])

  useEffect(() => {
    loadApplications()
  }, [loadApplications])

  const refreshStats = () => jobApi.stats().then(setStats).catch(() => {})

  const openCreateJob = () => {
    setEditingJob(null)
    setJobForm(emptyJob)
    setJobOpen(true)
  }

  const openEditJob = (job) => {
    setEditingJob(job)
    setJobForm({
      ...emptyJob,
      ...job,
      department: job.department || '',
      closing_date: job.closing_date || '',
    })
    setJobOpen(true)
  }

  const submitJob = async (event) => {
    event.preventDefault()
    setSaving(true)
    const payload = { ...jobForm }
    if (!payload.department) payload.department = null
    if (!payload.closing_date) payload.closing_date = null
    try {
      if (editingJob) {
        await jobApi.update(editingJob.id, payload)
        toast.success('Job posting updated.')
      } else {
        await jobApi.create(payload)
        toast.success('Job posted successfully.')
      }
      setJobOpen(false)
      loadJobs()
      refreshStats()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not save this job.'))
    } finally {
      setSaving(false)
    }
  }

  const submitCandidate = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await jobApi.createApplication(candidateForm)
      toast.success('Candidate added to the pipeline.')
      setCandidateOpen(false)
      setCandidateForm({ job: '', candidate_name: '', email: '', phone: '', resume_url: '', source: 'Website', notes: '' })
      loadApplications()
      loadJobs()
      refreshStats()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not add this candidate.'))
    } finally {
      setSaving(false)
    }
  }

  const moveStage = async (application, stage) => {
    try {
      await jobApi.moveStage(application.id, { stage })
      toast.success(`${application.candidate_name} moved to ${titleCase(stage)}.`)
      loadApplications()
      refreshStats()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const openApplicationsForJob = (job) => {
    setFilters({ stage: '', job: job.id })
    setAppsPage(1)
    setTab('pipeline')
  }

  const pipelineCounts = useMemo(() => {
    const counts = {}
    STAGES.forEach((stage) => { counts[stage] = 0 })
    applications.forEach((application) => {
      counts[application.stage] = (counts[application.stage] || 0) + 1
    })
    return counts
  }, [applications])

  return (
    <div>
      <PageHeader
        title="Recruitment"
        description="Post openings and move candidates through your hiring pipeline."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={() => setCandidateOpen(true)}>
              <Icon name="users" className="w-4 h-4" /> Add candidate
            </button>
            <button type="button" className="btn-primary" onClick={openCreateJob}>
              <Icon name="plus" className="w-4 h-4" /> Post a job
            </button>
          </>
        }
      />

      {error && (
        <div className="mb-4">
          <Alert tone="rose" onClose={() => setError('')}>{error}</Alert>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
        <StatCard label="Total jobs" value={stats?.total_jobs ?? 0} icon="briefcase" tone="indigo" />
        <StatCard label="Open positions" value={stats?.open_jobs ?? 0} icon="check" tone="emerald" />
        <StatCard label="Applications" value={stats?.total_applications ?? 0} icon="users" tone="sky" />
        <StatCard label="Hired" value={stats?.hired ?? 0} icon="sparkles" tone="violet" />
      </div>

      <Tabs
        tabs={[
          { value: 'jobs', label: 'Job postings', count: jobsMeta.count },
          { value: 'pipeline', label: 'Candidate pipeline', count: appsMeta.count },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'jobs' && (
        <>
          {jobsLoading ? (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, index) => (
                <div key={index} className="card p-5 space-y-3">
                  <div className="skeleton h-5 w-2/3" />
                  <div className="skeleton h-3 w-1/2" />
                  <div className="skeleton h-3 w-full" />
                  <div className="skeleton h-8 w-24" />
                </div>
              ))}
            </div>
          ) : jobs.length === 0 ? (
            <div className="card">
              <EmptyState
                icon="briefcase"
                title="No job postings yet"
                description="Create your first opening to start collecting applications."
                action={<button type="button" className="btn-primary" onClick={openCreateJob}>Post a job</button>}
              />
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {jobs.map((job) => (
                <div key={job.id} className="card p-5 flex flex-col hover:shadow-md transition-shadow">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-semibold text-slate-900">{job.title}</h3>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {job.department_name || 'No department'} · {job.location || (job.is_remote ? 'Remote' : '—')}
                      </p>
                    </div>
                    <Badge tone={statusTone(job.status)} dot>{job.status_display}</Badge>
                  </div>

                  <p className="text-sm text-slate-600 mt-3 line-clamp-2 flex-1">
                    {job.description || 'No description provided.'}
                  </p>

                  <div className="flex flex-wrap gap-1.5 mt-3">
                    <Badge tone="slate">{titleCase(job.employment_type)}</Badge>
                    <Badge tone="slate">{job.openings} opening(s)</Badge>
                    <Badge tone="slate">{job.experience_min}-{job.experience_max} yrs</Badge>
                    {job.salary_max ? <Badge tone="indigo">{currency(job.salary_min)} – {currency(job.salary_max)}</Badge> : null}
                  </div>

                  <div className="flex items-center justify-between mt-4 pt-4 border-t border-slate-100">
                    <button
                      type="button"
                      className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 inline-flex items-center gap-1"
                      onClick={() => openApplicationsForJob(job)}
                    >
                      <Icon name="users" className="w-3.5 h-3.5" /> {job.applications_count} candidates
                    </button>
                    <div className="flex gap-1">
                      <button type="button" className="btn-ghost btn-sm" onClick={() => openEditJob(job)}>
                        <Icon name="edit" className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {job.closing_date && (
                    <p className="text-[11px] text-slate-400 mt-2">Closes {formatDate(job.closing_date)}</p>
                  )}
                </div>
              ))}
            </div>
          )}
          <div className="card mt-4">
            <Pagination page={jobsMeta.page} pages={jobsMeta.pages} count={jobsMeta.count} pageSize={9} onChange={setJobsPage} />
          </div>
        </>
      )}

      {tab === 'pipeline' && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
            {STAGES.map((stage) => (
              <button
                key={stage}
                type="button"
                onClick={() => { setFilters({ ...filters, stage: filters.stage === stage ? '' : stage }); setAppsPage(1) }}
                className={`card p-3 text-left transition-all ${
                  filters.stage === stage ? 'ring-2 ring-indigo-500 border-indigo-200' : ''
                }`}
              >
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{titleCase(stage)}</p>
                <p className="text-xl font-bold text-slate-900 mt-1">{pipelineCounts[stage] || 0}</p>
              </button>
            ))}
          </div>

          <div className="card overflow-hidden">
            <div className="card-header flex-wrap">
              <p className="card-title">Candidates</p>
              <div className="flex gap-2">
                <select
                  className="select w-auto text-xs"
                  value={filters.job}
                  onChange={(event) => { setFilters({ ...filters, job: event.target.value }); setAppsPage(1) }}
                >
                  <option value="">All jobs</option>
                  {jobs.map((job) => (
                    <option key={job.id} value={job.id}>{job.title}</option>
                  ))}
                </select>
              </div>
            </div>

            {appsLoading ? (
              <LoadingRows rows={6} cols={6} />
            ) : applications.length === 0 ? (
              <EmptyState
                icon="users"
                title="No candidates found"
                description="Add candidates or adjust the filters."
                action={<button type="button" className="btn-primary" onClick={() => setCandidateOpen(true)}>Add candidate</button>}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full">
                  <thead className="bg-slate-50/80">
                    <tr>
                      <th className="th">Candidate</th>
                      <th className="th">Applied for</th>
                      <th className="th">Source</th>
                      <th className="th">Rating</th>
                      <th className="th">Applied</th>
                      <th className="th">Stage</th>
                    </tr>
                  </thead>
                  <tbody>
                    {applications.map((application) => (
                      <tr key={application.id} className="table-row">
                        <td className="td">
                          <p className="font-medium text-slate-800">{application.candidate_name}</p>
                          <p className="text-[11px] text-slate-500">{application.email}</p>
                        </td>
                        <td className="td">{application.job_title}</td>
                        <td className="td text-xs">{application.source || '—'}</td>
                        <td className="td">
                          <span className="text-amber-500">{'★'.repeat(application.rating || 0)}</span>
                          <span className="text-slate-200">{'★'.repeat(5 - (application.rating || 0))}</span>
                        </td>
                        <td className="td whitespace-nowrap text-xs">{formatDate(application.applied_at)}</td>
                        <td className="td">
                          <select
                            className="select w-auto text-xs py-1"
                            value={application.stage}
                            onChange={(event) => moveStage(application, event.target.value)}
                          >
                            {STAGES.map((stage) => (
                              <option key={stage} value={stage}>{titleCase(stage)}</option>
                            ))}
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pagination page={appsMeta.page} pages={appsMeta.pages} count={appsMeta.count} pageSize={10} onChange={setAppsPage} />
          </div>
        </div>
      )}

      <Modal
        open={jobOpen}
        onClose={() => setJobOpen(false)}
        title={editingJob ? 'Edit job posting' : 'Post a new job'}
        size="lg"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setJobOpen(false)}>Cancel</button>
            <button type="submit" form="job-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} {editingJob ? 'Save changes' : 'Publish job'}
            </button>
          </>
        }
      >
        <form id="job-form" onSubmit={submitJob} className="grid sm:grid-cols-2 gap-4">
          <Field label="Job title" required className="sm:col-span-2">
            <input className="input" required value={jobForm.title} onChange={(event) => setJobForm({ ...jobForm, title: event.target.value })} />
          </Field>
          <Field label="Department">
            <select className="select" value={jobForm.department} onChange={(event) => setJobForm({ ...jobForm, department: event.target.value })}>
              <option value="">Unassigned</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>{department.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Location">
            <input className="input" value={jobForm.location} onChange={(event) => setJobForm({ ...jobForm, location: event.target.value })} placeholder="Pune / Remote" />
          </Field>
          <Field label="Employment type">
            <select className="select" value={jobForm.employment_type} onChange={(event) => setJobForm({ ...jobForm, employment_type: event.target.value })}>
              {EMPLOYMENT_TYPES.map((type) => (
                <option key={type} value={type}>{titleCase(type)}</option>
              ))}
            </select>
          </Field>
          <Field label="Openings">
            <input type="number" min="1" className="input" value={jobForm.openings} onChange={(event) => setJobForm({ ...jobForm, openings: event.target.value })} />
          </Field>
          <Field label="Experience min (years)">
            <input type="number" min="0" className="input" value={jobForm.experience_min} onChange={(event) => setJobForm({ ...jobForm, experience_min: event.target.value })} />
          </Field>
          <Field label="Experience max (years)">
            <input type="number" min="0" className="input" value={jobForm.experience_max} onChange={(event) => setJobForm({ ...jobForm, experience_max: event.target.value })} />
          </Field>
          <Field label="Salary min">
            <input type="number" min="0" className="input" value={jobForm.salary_min} onChange={(event) => setJobForm({ ...jobForm, salary_min: event.target.value })} />
          </Field>
          <Field label="Salary max">
            <input type="number" min="0" className="input" value={jobForm.salary_max} onChange={(event) => setJobForm({ ...jobForm, salary_max: event.target.value })} />
          </Field>
          <Field label="Status">
            <select className="select" value={jobForm.status} onChange={(event) => setJobForm({ ...jobForm, status: event.target.value })}>
              {['DRAFT', 'OPEN', 'ON_HOLD', 'CLOSED'].map((status) => (
                <option key={status} value={status}>{titleCase(status)}</option>
              ))}
            </select>
          </Field>
          <Field label="Closing date">
            <input type="date" min={todayISO()} className="input" value={jobForm.closing_date} onChange={(event) => setJobForm({ ...jobForm, closing_date: event.target.value })} />
          </Field>
          <Field label="Description" className="sm:col-span-2">
            <textarea className="input min-h-[90px]" value={jobForm.description} onChange={(event) => setJobForm({ ...jobForm, description: event.target.value })} />
          </Field>
          <Field label="Requirements" className="sm:col-span-2">
            <textarea className="input min-h-[90px]" value={jobForm.requirements} onChange={(event) => setJobForm({ ...jobForm, requirements: event.target.value })} />
          </Field>
        </form>
      </Modal>

      <Modal
        open={candidateOpen}
        onClose={() => setCandidateOpen(false)}
        title="Add candidate"
        size="md"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setCandidateOpen(false)}>Cancel</button>
            <button type="submit" form="candidate-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Add candidate
            </button>
          </>
        }
      >
        <form id="candidate-form" onSubmit={submitCandidate} className="grid sm:grid-cols-2 gap-4">
          <Field label="Applying for" required className="sm:col-span-2">
            <select
              className="select"
              required
              value={candidateForm.job}
              onChange={(event) => setCandidateForm({ ...candidateForm, job: event.target.value })}
            >
              <option value="">Select a job</option>
              {jobs.map((job) => (
                <option key={job.id} value={job.id}>{job.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Full name" required>
            <input className="input" required value={candidateForm.candidate_name} onChange={(event) => setCandidateForm({ ...candidateForm, candidate_name: event.target.value })} />
          </Field>
          <Field label="Email" required>
            <input type="email" className="input" required value={candidateForm.email} onChange={(event) => setCandidateForm({ ...candidateForm, email: event.target.value })} />
          </Field>
          <Field label="Phone">
            <input className="input" value={candidateForm.phone} onChange={(event) => setCandidateForm({ ...candidateForm, phone: event.target.value })} />
          </Field>
          <Field label="Source">
            <select className="select" value={candidateForm.source} onChange={(event) => setCandidateForm({ ...candidateForm, source: event.target.value })}>
              {['Website', 'Referral', 'LinkedIn', 'Agency', 'Campus'].map((source) => (
                <option key={source} value={source}>{source}</option>
              ))}
            </select>
          </Field>
          <Field label="Resume URL" className="sm:col-span-2">
            <input className="input" value={candidateForm.resume_url} onChange={(event) => setCandidateForm({ ...candidateForm, resume_url: event.target.value })} placeholder="https://…" />
          </Field>
          <Field label="Notes" className="sm:col-span-2">
            <textarea className="input min-h-[80px]" value={candidateForm.notes} onChange={(event) => setCandidateForm({ ...candidateForm, notes: event.target.value })} />
          </Field>
        </form>
      </Modal>
    </div>
  )
}
