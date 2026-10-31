import { useCallback, useEffect, useMemo, useState } from 'react'
import payrollApi from '../api/payrollApi'
import employeeApi from '../api/employeeApi'
import { errorMessage } from '../api/axios'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Avatar,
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
import { currency, formatDateTime, monthName, titleCase } from '../lib/format'

const NOW = new Date()
const YEARS = [NOW.getFullYear(), NOW.getFullYear() - 1, NOW.getFullYear() - 2]
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)

export default function Payroll() {
  const { canManage } = useAuth()
  const toast = useToast()

  const [tab, setTab] = useState(canManage ? 'runs' : 'my')

  const [runs, setRuns] = useState([])
  const [runsMeta, setRunsMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [runsPage, setRunsPage] = useState(1)
  const [runsLoading, setRunsLoading] = useState(true)

  const [payslips, setPayslips] = useState([])
  const [payslipMeta, setPayslipMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [payslipPage, setPayslipPage] = useState(1)
  const [payslipFilter, setPayslipFilter] = useState({ year: NOW.getFullYear(), month: '' })
  const [payslipsLoading, setPayslipsLoading] = useState(true)
  const [stats, setStats] = useState(null)

  const [structures, setStructures] = useState([])
  const [structuresPage, setStructuresPage] = useState(1)
  const [structuresMeta, setStructuresMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [employees, setEmployees] = useState([])

  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)

  const [createOpen, setCreateOpen] = useState(false)
  const [runForm, setRunForm] = useState({
    month: NOW.getMonth() + 1,
    year: NOW.getFullYear(),
    notes: '',
  })

  const [viewingRun, setViewingRun] = useState(null)
  const [runPayslips, setRunPayslips] = useState([])
  const [runPayslipsLoading, setRunPayslipsLoading] = useState(false)

  const [structureOpen, setStructureOpen] = useState(false)
  const [structureForm, setStructureForm] = useState({
    employee: '',
    basic: '',
    hra: '',
    conveyance: '',
    medical: '',
    special_allowance: '',
    provident_fund_percent: '12',
    tax_percent: '10',
    professional_tax: '200',
  })

  const loadRuns = useCallback(async () => {
    setRunsLoading(true)
    try {
      const data = await payrollApi.runs({ page: runsPage, page_size: 8 })
      setRuns(data.results || [])
      setRunsMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
    } catch (err) {
      setError(errorMessage(err, 'Unable to load payroll runs.'))
    } finally {
      setRunsLoading(false)
    }
  }, [runsPage])

  const loadPayslips = useCallback(async () => {
    setPayslipsLoading(true)
    try {
      const params = { page: payslipPage, page_size: 10 }
      if (payslipFilter.year) params.year = payslipFilter.year
      if (payslipFilter.month) params.month = payslipFilter.month
      const [data, statsData] = await Promise.all([
        payrollApi.payslips(params),
        payrollApi.payslipStats(payslipFilter).catch(() => null),
      ])
      setPayslips(data.results || [])
      setPayslipMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
      setStats(statsData)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load payslips.'))
    } finally {
      setPayslipsLoading(false)
    }
  }, [payslipPage, payslipFilter])

  const loadStructures = useCallback(async () => {
    try {
      const data = await payrollApi.structures({ page: structuresPage, page_size: 10 })
      setStructures(data.results || [])
      setStructuresMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
    } catch (err) {
      setError(errorMessage(err, 'Unable to load salary structures.'))
    }
  }, [structuresPage])

  useEffect(() => {
    if (canManage) loadRuns()
  }, [canManage, loadRuns])

  useEffect(() => {
    loadPayslips()
  }, [loadPayslips])

  useEffect(() => {
    if (canManage) {
      loadStructures()
      employeeApi.list({ page_size: 200 }).then((data) => setEmployees(data.results || [])).catch(() => {})
    }
  }, [canManage, loadStructures])

  const createRun = async (event) => {
    event.preventDefault()
    setBusyId('create')
    setError('')
    try {
      const run = await payrollApi.createRun(runForm)
      await payrollApi.generate(run.id)
      toast.success(`Payroll generated for ${monthName(run.month)} ${run.year}.`)
      setCreateOpen(false)
      loadRuns()
      loadPayslips()
    } catch (err) {
      setError(errorMessage(err, 'Could not create the payroll run.'))
    } finally {
      setBusyId(null)
    }
  }

  const runAction = async (run, action) => {
    setBusyId(`${action}-${run.id}`)
    try {
      if (action === 'generate') {
        await payrollApi.generate(run.id)
        toast.success('Payroll regenerated.')
      } else if (action === 'publish') {
        await payrollApi.publish(run.id)
        toast.success('Payroll published. Payslips marked as paid.')
      } else if (action === 'delete') {
        await payrollApi.removeRun(run.id)
        toast.success('Draft run deleted.')
      }
      loadRuns()
      loadPayslips()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  const openRun = async (run) => {
    setViewingRun(run)
    setRunPayslipsLoading(true)
    try {
      const data = await payrollApi.runPayslips(run.id)
      setRunPayslips(data)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setRunPayslipsLoading(false)
    }
  }

  const saveStructure = async (event) => {
    event.preventDefault()
    setBusyId('structure')
    try {
      await payrollApi.createStructure(structureForm)
      toast.success('Salary structure saved.')
      setStructureOpen(false)
      loadStructures()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  const bulkStructures = async () => {
    setBusyId('bulk')
    try {
      const result = await payrollApi.bulkCreateStructures()
      toast.success(`${result.created} salary structures created.`)
      loadStructures()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  const tabs = useMemo(() => {
    if (!canManage) return [{ value: 'my', label: 'My payslips' }]
    return [
      { value: 'runs', label: 'Payroll runs', count: runsMeta.count },
      { value: 'payslips', label: 'Payslips', count: payslipMeta.count },
      { value: 'structures', label: 'Salary structures', count: structuresMeta.count },
    ]
  }, [canManage, runsMeta.count, payslipMeta.count, structuresMeta.count])

  return (
    <div>
      <PageHeader
        title="Payroll"
        description="Generate payslips from attendance and salary structures."
        actions={
          canManage ? (
            <>
              <button type="button" className="btn-secondary" onClick={bulkStructures} disabled={busyId === 'bulk'}>
                {busyId === 'bulk' ? <Spinner className="w-4 h-4" /> : <Icon name="sparkles" className="w-4 h-4" />}
                Default structures
              </button>
              <button type="button" className="btn-primary" onClick={() => setCreateOpen(true)}>
                <Icon name="plus" className="w-4 h-4" /> Run payroll
              </button>
            </>
          ) : null
        }
      />

      {error && (
        <div className="mb-4">
          <Alert tone="rose" onClose={() => setError('')}>
            {error}
          </Alert>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
        <StatCard label="Payslips" value={payslipMeta.count} icon="wallet" tone="indigo" hint={`For ${payslipFilter.year || 'all years'}`} />
        <StatCard label="Total gross" value={currency(stats?.total_gross ?? 0)} icon="chart" tone="sky" />
        <StatCard label="Total net" value={currency(stats?.total_net ?? 0)} icon="check" tone="emerald" />
        <StatCard label="Average net" value={currency(stats?.average_net ?? 0)} icon="users" tone="violet" />
      </div>

      <Tabs tabs={tabs} active={tab} onChange={setTab} />

      {tab === 'runs' && canManage && (
        <div className="card overflow-hidden">
          {runsLoading ? (
            <LoadingRows rows={5} cols={6} />
          ) : runs.length === 0 ? (
            <EmptyState
              icon="wallet"
              title="No payroll runs yet"
              description="Create a run for a month and we will calculate payslips from attendance."
              action={
                <button type="button" className="btn-primary" onClick={() => setCreateOpen(true)}>
                  Run payroll
                </button>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead className="bg-slate-50/80">
                  <tr>
                    <th className="th">Period</th>
                    <th className="th">Employees</th>
                    <th className="th">Gross</th>
                    <th className="th">Deductions</th>
                    <th className="th">Net</th>
                    <th className="th">Status</th>
                    <th className="th text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => (
                    <tr key={run.id} className="table-row">
                      <td className="td">
                        <p className="font-semibold text-slate-800">{monthName(run.month)} {run.year}</p>
                        <p className="text-[11px] text-slate-500">
                          {run.processed_at ? `Processed ${formatDateTime(run.processed_at)}` : 'Not processed'}
                        </p>
                      </td>
                      <td className="td">{run.payslip_count}</td>
                      <td className="td whitespace-nowrap">{currency(run.total_gross)}</td>
                      <td className="td whitespace-nowrap text-rose-600">-{currency(run.total_deductions)}</td>
                      <td className="td whitespace-nowrap font-semibold">{currency(run.total_net)}</td>
                      <td className="td">
                        <Badge tone={statusTone(run.status)} dot>{titleCase(run.status)}</Badge>
                      </td>
                      <td className="td">
                        <div className="flex justify-end gap-1">
                          <button type="button" className="btn-ghost btn-sm" onClick={() => openRun(run)}>
                            View
                          </button>
                          {run.status === 'DRAFT' && (
                            <button
                              type="button"
                              className="btn-sm btn bg-indigo-50 text-indigo-700 hover:bg-indigo-100"
                              onClick={() => runAction(run, 'generate')}
                              disabled={busyId === `generate-${run.id}`}
                            >
                              {busyId === `generate-${run.id}` ? <Spinner className="w-3.5 h-3.5" /> : <Icon name="play" className="w-3.5 h-3.5" />}
                              Generate
                            </button>
                          )}
                          {run.status === 'PROCESSED' && (
                            <button
                              type="button"
                              className="btn-sm btn bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                              onClick={() => runAction(run, 'publish')}
                              disabled={busyId === `publish-${run.id}`}
                            >
                              Publish
                            </button>
                          )}
                          {run.status === 'DRAFT' && (
                            <button
                              type="button"
                              className="btn-ghost btn-sm text-rose-600 hover:bg-rose-50"
                              onClick={() => runAction(run, 'delete')}
                            >
                              <Icon name="trash" className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={runsMeta.page} pages={runsMeta.pages} count={runsMeta.count} pageSize={8} onChange={setRunsPage} />
        </div>
      )}

      {(tab === 'payslips' || tab === 'my') && (
        <div className="card overflow-hidden">
          <div className="card-header">
            <p className="card-title">{tab === 'my' ? 'My payslips' : 'All payslips'}</p>
            <div className="flex gap-2">
              <select
                className="select w-auto text-xs"
                value={payslipFilter.year}
                onChange={(event) => { setPayslipFilter({ ...payslipFilter, year: event.target.value }); setPayslipPage(1) }}
              >
                <option value="">All years</option>
                {YEARS.map((year) => (
                  <option key={year} value={year}>{year}</option>
                ))}
              </select>
              <select
                className="select w-auto text-xs"
                value={payslipFilter.month}
                onChange={(event) => { setPayslipFilter({ ...payslipFilter, month: event.target.value }); setPayslipPage(1) }}
              >
                <option value="">All months</option>
                {MONTHS.map((month) => (
                  <option key={month} value={month}>{monthName(month)}</option>
                ))}
              </select>
            </div>
          </div>

          {payslipsLoading ? (
            <LoadingRows rows={6} cols={6} />
          ) : payslips.length === 0 ? (
            <EmptyState icon="wallet" title="No payslips" description="Payslips appear once payroll is generated." />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead className="bg-slate-50/80">
                  <tr>
                    <th className="th">Employee</th>
                    <th className="th">Period</th>
                    <th className="th">Gross</th>
                    <th className="th">Deductions</th>
                    <th className="th">Net pay</th>
                    <th className="th">Status</th>
                    {canManage && <th className="th text-right">Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {payslips.map((slip) => (
                    <tr key={slip.id} className="table-row">
                      <td className="td">
                        <div className="flex items-center gap-2.5">
                          <Avatar name={slip.employee_name} size="xs" />
                          <div>
                            <p className="font-medium text-slate-800">{slip.employee_name}</p>
                            <p className="text-[11px] text-slate-500">{slip.employee_code} · {slip.department || '—'}</p>
                          </div>
                        </div>
                      </td>
                      <td className="td whitespace-nowrap">{monthName(slip.month)} {slip.year}</td>
                      <td className="td whitespace-nowrap">{currency(slip.gross)}</td>
                      <td className="td whitespace-nowrap text-rose-600">-{currency(slip.total_deductions)}</td>
                      <td className="td whitespace-nowrap font-semibold">{currency(slip.net_pay)}</td>
                      <td className="td"><Badge tone={statusTone(slip.status)} dot>{titleCase(slip.status)}</Badge></td>
                      {canManage && (
                        <td className="td text-right">
                          {slip.status !== 'PAID' ? (
                            <button
                              type="button"
                              className="btn-ghost btn-sm text-emerald-600"
                              onClick={async () => {
                                try {
                                  await payrollApi.markPaid(slip.id)
                                  toast.success('Marked as paid.')
                                  loadPayslips()
                                } catch (err) {
                                  toast.error(errorMessage(err))
                                }
                              }}
                            >
                              Mark paid
                            </button>
                          ) : (
                            <span className="text-xs text-slate-400">Paid</span>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={payslipMeta.page} pages={payslipMeta.pages} count={payslipMeta.count} pageSize={10} onChange={setPayslipPage} />
        </div>
      )}

      {tab === 'structures' && canManage && (
        <div className="card overflow-hidden">
          <div className="card-header">
            <p className="card-title">Salary structures</p>
            <button type="button" className="btn-secondary btn-sm" onClick={() => setStructureOpen(true)}>
              <Icon name="plus" className="w-4 h-4" /> New structure
            </button>
          </div>
          {structures.length === 0 ? (
            <EmptyState icon="wallet" title="No structures configured" description="Create one per employee or generate defaults." />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead className="bg-slate-50/80">
                  <tr>
                    <th className="th">Employee</th>
                    <th className="th">Basic</th>
                    <th className="th">HRA</th>
                    <th className="th">Allowances</th>
                    <th className="th">Monthly gross</th>
                    <th className="th">Annual CTC</th>
                  </tr>
                </thead>
                <tbody>
                  {structures.map((structure) => (
                    <tr key={structure.id} className="table-row">
                      <td className="td">
                        <p className="font-medium text-slate-800">{structure.employee_name}</p>
                        <p className="text-[11px] text-slate-500">{structure.employee_code}</p>
                      </td>
                      <td className="td">{currency(structure.basic)}</td>
                      <td className="td">{currency(structure.hra)}</td>
                      <td className="td">
                        {currency(
                          Number(structure.conveyance) +
                            Number(structure.medical) +
                            Number(structure.special_allowance),
                        )}
                      </td>
                      <td className="td font-semibold">{currency(structure.monthly_gross)}</td>
                      <td className="td">{currency(structure.annual_ctc)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={structuresMeta.page} pages={structuresMeta.pages} count={structuresMeta.count} pageSize={10} onChange={setStructuresPage} />
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Run payroll"
        description="We will build payslips from attendance, overtime and salary structures."
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="run-form" className="btn-primary" disabled={busyId === 'create'}>
              {busyId === 'create' && <Spinner className="w-4 h-4 text-white" />} Generate payroll
            </button>
          </>
        }
      >
        <form id="run-form" onSubmit={createRun} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Month" required>
              <select
                className="select"
                value={runForm.month}
                onChange={(event) => setRunForm({ ...runForm, month: Number(event.target.value) })}
              >
                {MONTHS.map((month) => (
                  <option key={month} value={month}>{monthName(month)}</option>
                ))}
              </select>
            </Field>
            <Field label="Year" required>
              <select
                className="select"
                value={runForm.year}
                onChange={(event) => setRunForm({ ...runForm, year: Number(event.target.value) })}
              >
                {[NOW.getFullYear(), NOW.getFullYear() - 1].map((year) => (
                  <option key={year} value={year}>{year}</option>
                ))}
              </select>
            </Field>
          </div>
          <Field label="Notes">
            <input
              className="input"
              value={runForm.notes}
              onChange={(event) => setRunForm({ ...runForm, notes: event.target.value })}
              placeholder="e.g. October cycle with festival bonus"
            />
          </Field>
          <p className="text-xs text-slate-500 bg-slate-50 rounded-xl p-3">
            Employees must have an active status. A salary structure is optional — we fall back to a
            50/20/30 split of the employee base salary.
          </p>
        </form>
      </Modal>

      <Modal
        open={Boolean(viewingRun)}
        onClose={() => setViewingRun(null)}
        title={viewingRun ? `Payslips · ${monthName(viewingRun.month)} ${viewingRun.year}` : 'Payslips'}
        size="lg"
      >
        {runPayslipsLoading ? (
          <LoadingRows rows={5} cols={5} />
        ) : runPayslips.length === 0 ? (
          <EmptyState icon="wallet" title="No payslips in this run" />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead>
                <tr>
                  <th className="th">Employee</th>
                  <th className="th">Present</th>
                  <th className="th">Gross</th>
                  <th className="th">Deductions</th>
                  <th className="th">Net</th>
                </tr>
              </thead>
              <tbody>
                {runPayslips.map((slip) => (
                  <tr key={slip.id} className="table-row">
                    <td className="td">
                      <p className="font-medium text-slate-800">{slip.employee_name}</p>
                      <p className="text-[11px] text-slate-500">{slip.employee_code}</p>
                    </td>
                    <td className="td">{slip.days_present} days</td>
                    <td className="td">{currency(slip.gross)}</td>
                    <td className="td text-rose-600">-{currency(slip.total_deductions)}</td>
                    <td className="td font-semibold">{currency(slip.net_pay)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>

      <Modal
        open={structureOpen}
        onClose={() => setStructureOpen(false)}
        title="New salary structure"
        size="md"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setStructureOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="structure-form" className="btn-primary" disabled={busyId === 'structure'}>
              {busyId === 'structure' && <Spinner className="w-4 h-4 text-white" />} Save structure
            </button>
          </>
        }
      >
        <form id="structure-form" onSubmit={saveStructure} className="grid sm:grid-cols-2 gap-4">
          <Field label="Employee" required className="sm:col-span-2">
            <select
              className="select"
              required
              value={structureForm.employee}
              onChange={(event) => setStructureForm({ ...structureForm, employee: event.target.value })}
            >
              <option value="">Select employee</option>
              {employees.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.full_name} ({employee.employee_id})
                </option>
              ))}
            </select>
          </Field>
          {[
            ['basic', 'Basic salary'],
            ['hra', 'HRA'],
            ['conveyance', 'Conveyance'],
            ['medical', 'Medical allowance'],
            ['special_allowance', 'Special allowance'],
          ].map(([key, label]) => (
            <Field key={key} label={label}>
              <input
                type="number"
                min="0"
                step="0.01"
                className="input"
                value={structureForm[key]}
                onChange={(event) => setStructureForm({ ...structureForm, [key]: event.target.value })}
              />
            </Field>
          ))}
          <Field label="PF %">
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              className="input"
              value={structureForm.provident_fund_percent}
              onChange={(event) => setStructureForm({ ...structureForm, provident_fund_percent: event.target.value })}
            />
          </Field>
          <Field label="Tax %">
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              className="input"
              value={structureForm.tax_percent}
              onChange={(event) => setStructureForm({ ...structureForm, tax_percent: event.target.value })}
            />
          </Field>
          <Field label="Professional tax">
            <input
              type="number"
              min="0"
              step="0.01"
              className="input"
              value={structureForm.professional_tax}
              onChange={(event) => setStructureForm({ ...structureForm, professional_tax: event.target.value })}
            />
          </Field>
        </form>
      </Modal>
    </div>
  )
}
