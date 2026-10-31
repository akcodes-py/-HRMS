import { useCallback, useEffect, useMemo, useState } from 'react'
import employeeApi, { departmentApi, designationApi } from '../api/employeeApi'
import { errorMessage } from '../api/axios'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Avatar,
  Badge,
  ConfirmDialog,
  EmptyState,
  Field,
  LoadingRows,
  Modal,
  PageHeader,
  Pagination,
  Spinner,
  statusTone,
} from '../components/ui'
import { classNames, currency, formatDate, titleCase } from '../lib/format'

const emptyForm = {
  first_name: '',
  last_name: '',
  email: '',
  phone: '',
  role: 'EMPLOYEE',
  department: '',
  designation: '',
  manager: '',
  employment_type: 'FULL_TIME',
  status: 'ACTIVE',
  date_of_joining: new Date().toISOString().slice(0, 10),
  date_of_birth: '',
  base_salary: '',
  work_location: '',
  bank_name: '',
  bank_account: '',
  ifsc: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
  password: '',
}

const EMPLOYMENT_TYPES = ['FULL_TIME', 'PART_TIME', 'CONTRACT', 'INTERN']
const STATUSES = ['ACTIVE', 'PROBATION', 'ON_LEAVE', 'RESIGNED', 'TERMINATED']
const ROLES = ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN']

export default function Employees() {
  const { canManage, isAdmin } = useAuth()
  const toast = useToast()

  const [rows, setRows] = useState([])
  const [meta, setMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filters, setFilters] = useState({ search: '', department: '', status: '', page: 1 })

  const [departments, setDepartments] = useState([])
  const [designations, setDesignations] = useState([])
  const [allEmployees, setAllEmployees] = useState([])

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(emptyForm)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const [viewing, setViewing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [deleteLoading, setDeleteLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { page: filters.page, page_size: 10 }
      if (filters.search) params.search = filters.search
      if (filters.department) params.department = filters.department
      if (filters.status) params.status = filters.status
      const data = await employeeApi.list(params)
      setRows(data.results || [])
      setMeta({ count: data.count || 0, pages: data.pages || 1, page: data.page || 1 })
    } catch (err) {
      setError(errorMessage(err, 'Unable to load employees.'))
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    Promise.all([
      departmentApi.list({ page_size: 100 }).catch(() => []),
      designationApi.list({ page_size: 200 }).catch(() => []),
      employeeApi.list({ page_size: 200 }).catch(() => ({ results: [] })),
    ]).then(([departmentsData, designationsData, employeesData]) => {
      setDepartments(departmentsData)
      setDesignations(designationsData)
      setAllEmployees(employeesData.results || [])
    })
  }, [])

  const filteredDesignations = useMemo(() => {
    if (!form.department) return designations
    return designations.filter((item) => String(item.department) === String(form.department))
  }, [designations, form.department])

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm)
    setFormError('')
    setFormOpen(true)
  }

  const openEdit = async (employee) => {
    let data = employee
    if (!employee.user_email) {
      try {
        data = await employeeApi.get(employee.id)
      } catch (err) {
        toast.error(errorMessage(err))
        return
      }
    }
    setEditing(data)
    setForm({
      ...emptyForm,
      first_name: data.full_name?.split(' ')[0] || '',
      last_name: data.full_name?.split(' ').slice(1).join(' ') || '',
      email: data.user_email || '',
      phone: data.user_phone || '',
      role: data.user_role || 'EMPLOYEE',
      department: data.department || '',
      designation: data.designation || '',
      manager: data.manager || '',
      employment_type: data.employment_type || 'FULL_TIME',
      status: data.status || 'ACTIVE',
      date_of_joining: data.date_of_joining || '',
      date_of_birth: data.date_of_birth || '',
      base_salary: data.base_salary || '',
      work_location: data.work_location || '',
      bank_name: data.bank_name || '',
      bank_account: data.bank_account || '',
      ifsc: data.ifsc || '',
      emergency_contact_name: data.emergency_contact_name || '',
      emergency_contact_phone: data.emergency_contact_phone || '',
    })
    setFormError('')
    setFormOpen(true)
  }

  const handleView = async (employee) => {
    try {
      const data = await employeeApi.get(employee.id)
      setViewing(data)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    setFormError('')
    const payload = { ...form }
    ;['department', 'designation', 'manager'].forEach((key) => {
      if (!payload[key]) payload[key] = null
    })
    if (!payload.password) delete payload.password
    try {
      if (editing) {
        await employeeApi.update(editing.id, payload)
        toast.success('Employee updated successfully.')
      } else {
        await employeeApi.create(payload)
        toast.success('Employee onboarded successfully.')
      }
      setFormOpen(false)
      load()
    } catch (err) {
      setFormError(errorMessage(err, 'Could not save this employee.'))
    } finally {
      setSaving(false)
    }
  }

  const confirmDelete = async () => {
    setDeleteLoading(true)
    try {
      await employeeApi.remove(deleting.id)
      toast.success('Employee removed.')
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setDeleteLoading(false)
    }
  }

  const exportCsv = async () => {
    try {
      const response = await employeeApi.exportCsv()
      const url = URL.createObjectURL(new Blob([response.data]))
      const link = document.createElement('a')
      link.href = url
      link.download = 'employees.csv'
      link.click()
      URL.revokeObjectURL(url)
      toast.success('Employee directory exported.')
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  const update = (key) => (event) => setForm({ ...form, [key]: event.target.value })

  return (
    <div>
      <PageHeader
        title="Employees"
        description="Your single source of truth for everyone on the team."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={exportCsv}>
              <Icon name="download" className="w-4 h-4" /> Export CSV
            </button>
            {canManage && (
              <button type="button" className="btn-primary" onClick={openCreate}>
                <Icon name="plus" className="w-4 h-4" /> Add employee
              </button>
            )}
          </>
        }
      />

      <div className="card mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative">
            <Icon name="search" className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              className="input pl-9"
              placeholder="Search name, email or ID…"
              value={filters.search}
              onChange={(event) => setFilters({ ...filters, search: event.target.value, page: 1 })}
            />
          </div>
          <select
            className="select"
            value={filters.department}
            onChange={(event) => setFilters({ ...filters, department: event.target.value, page: 1 })}
          >
            <option value="">All departments</option>
            {departments.map((department) => (
              <option key={department.id} value={department.id}>
                {department.name}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={filters.status}
            onChange={(event) => setFilters({ ...filters, status: event.target.value, page: 1 })}
          >
            <option value="">Any status</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {titleCase(status)}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setFilters({ search: '', department: '', status: '', page: 1 })}
          >
            <Icon name="refresh" className="w-4 h-4" /> Reset filters
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4">
          <Alert tone="rose">{error}</Alert>
        </div>
      )}

      <div className="card overflow-hidden">
        {loading ? (
          <LoadingRows rows={8} cols={6} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="users"
            title="No employees found"
            description="Adjust your filters or onboard your first employee."
            action={
              canManage ? (
                <button type="button" className="btn-primary" onClick={openCreate}>
                  <Icon name="plus" className="w-4 h-4" /> Add employee
                </button>
              ) : null
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="bg-slate-50/80">
                <tr>
                  <th className="th">Employee</th>
                  <th className="th">Department</th>
                  <th className="th">Designation</th>
                  <th className="th">Status</th>
                  <th className="th">Joined</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((employee) => (
                  <tr key={employee.id} className="table-row">
                    <td className="td">
                      <div className="flex items-center gap-3">
                        <Avatar name={employee.full_name} size="sm" />
                        <div className="min-w-0">
                          <p className="font-semibold text-slate-800 truncate">{employee.full_name}</p>
                          <p className="text-xs text-slate-500 truncate">
                            {employee.employee_id} · {employee.email}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="td">{employee.department_name || '—'}</td>
                    <td className="td">
                      <p>{employee.designation_title || '—'}</p>
                      <p className="text-xs text-slate-500">{titleCase(employee.employment_type)}</p>
                    </td>
                    <td className="td">
                      <Badge tone={statusTone(employee.status)} dot>
                        {titleCase(employee.status)}
                      </Badge>
                    </td>
                    <td className="td whitespace-nowrap">{formatDate(employee.date_of_joining)}</td>
                    <td className="td">
                      <div className="flex items-center justify-end gap-1">
                        <button type="button" className="btn-ghost btn-sm" onClick={() => handleView(employee)}>
                          View
                        </button>
                        {canManage && (
                          <button type="button" className="btn-ghost btn-sm" onClick={() => openEdit(employee)}>
                            <Icon name="edit" className="w-4 h-4" />
                          </button>
                        )}
                        {canManage && (
                          <button
                            type="button"
                            className="btn-ghost btn-sm text-rose-600 hover:bg-rose-50"
                            onClick={() => setDeleting(employee)}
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
        <Pagination
          page={meta.page}
          pages={meta.pages}
          count={meta.count}
          pageSize={10}
          onChange={(page) => setFilters({ ...filters, page })}
        />
      </div>

      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editing ? `Edit ${editing.full_name}` : 'Onboard a new employee'}
        description={
          editing
            ? 'Update role, compensation and personal details.'
            : 'Creates a login account and employee profile.'
        }
        size="lg"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setFormOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="employee-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />}
              {editing ? 'Save changes' : 'Create employee'}
            </button>
          </>
        }
      >
        {formError && (
          <div className="mb-4">
            <Alert tone="rose">{formError}</Alert>
          </div>
        )}
        <form id="employee-form" onSubmit={submit} className="space-y-5">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3">Identity</p>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="First name" required>
                <input className="input" required value={form.first_name} onChange={update('first_name')} />
              </Field>
              <Field label="Last name">
                <input className="input" value={form.last_name} onChange={update('last_name')} />
              </Field>
              <Field label="Work email" required>
                <input type="email" className="input" required value={form.email} onChange={update('email')} />
              </Field>
              <Field label="Phone">
                <input className="input" value={form.phone} onChange={update('phone')} />
              </Field>
              <Field label="System role" hint={isAdmin ? 'Admins get full access.' : 'Only admins can grant admin.'}>
                <select className="select" value={form.role} onChange={update('role')}>
                  {ROLES.filter((role) => isAdmin || role !== 'ADMIN').map((role) => (
                    <option key={role} value={role}>
                      {titleCase(role)}
                    </option>
                  ))}
                </select>
              </Field>
              {!editing && (
                <Field label="Temporary password" hint="Defaults to Welcome@123 if left blank.">
                  <input type="password" className="input" value={form.password} onChange={update('password')} />
                </Field>
              )}
            </div>
          </div>

          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3">Organisation</p>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Department">
                <select
                  className="select"
                  value={form.department}
                  onChange={(event) => setForm({ ...form, department: event.target.value, designation: '' })}
                >
                  <option value="">Unassigned</option>
                  {departments.map((department) => (
                    <option key={department.id} value={department.id}>
                      {department.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Designation">
                <select className="select" value={form.designation} onChange={update('designation')}>
                  <option value="">Unassigned</option>
                  {filteredDesignations.map((designation) => (
                    <option key={designation.id} value={designation.id}>
                      {designation.title}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Reporting manager">
                <select className="select" value={form.manager} onChange={update('manager')}>
                  <option value="">No manager</option>
                  {allEmployees
                    .filter((employee) => !editing || employee.id !== editing.id)
                    .map((employee) => (
                      <option key={employee.id} value={employee.id}>
                        {employee.full_name} ({employee.employee_id})
                      </option>
                    ))}
                </select>
              </Field>
              <Field label="Work location">
                <input className="input" value={form.work_location} onChange={update('work_location')} placeholder="Pune / Remote" />
              </Field>
              <Field label="Employment type">
                <select className="select" value={form.employment_type} onChange={update('employment_type')}>
                  {EMPLOYMENT_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {titleCase(type)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Status">
                <select className="select" value={form.status} onChange={update('status')}>
                  {STATUSES.map((status) => (
                    <option key={status} value={status}>
                      {titleCase(status)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Joining date">
                <input type="date" className="input" value={form.date_of_joining} onChange={update('date_of_joining')} />
              </Field>
              <Field label="Date of birth">
                <input type="date" className="input" value={form.date_of_birth} onChange={update('date_of_birth')} />
              </Field>
            </div>
          </div>

          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3">Compensation & finance</p>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Monthly base salary" hint="Used as the fallback for payroll if no structure exists.">
                <input type="number" min="0" step="0.01" className="input" value={form.base_salary} onChange={update('base_salary')} />
              </Field>
              <Field label="Bank name">
                <input className="input" value={form.bank_name} onChange={update('bank_name')} />
              </Field>
              <Field label="Account number">
                <input className="input" value={form.bank_account} onChange={update('bank_account')} />
              </Field>
              <Field label="IFSC">
                <input className="input" value={form.ifsc} onChange={update('ifsc')} />
              </Field>
            </div>
          </div>

          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3">Emergency contact</p>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Contact name">
                <input className="input" value={form.emergency_contact_name} onChange={update('emergency_contact_name')} />
              </Field>
              <Field label="Contact phone">
                <input className="input" value={form.emergency_contact_phone} onChange={update('emergency_contact_phone')} />
              </Field>
            </div>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(viewing)}
        onClose={() => setViewing(null)}
        title="Employee profile"
        size="md"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setViewing(null)}>
              Close
            </button>
            {canManage && (
              <button
                type="button"
                className="btn-primary"
                onClick={() => {
                  const target = viewing
                  setViewing(null)
                  openEdit(target)
                }}
              >
                <Icon name="edit" className="w-4 h-4" /> Edit
              </button>
            )}
          </>
        }
      >
        {viewing && (
          <div className="space-y-5">
            <div className="flex items-center gap-4">
              <Avatar name={viewing.full_name} size="lg" />
              <div>
                <p className="text-lg font-bold text-slate-900">{viewing.full_name}</p>
                <p className="text-sm text-slate-500">
                  {viewing.designation_title || 'No designation'} · {viewing.department_name || 'Unassigned'}
                </p>
                <div className="flex items-center gap-2 mt-2">
                  <Badge tone={statusTone(viewing.status)} dot>{titleCase(viewing.status)}</Badge>
                  <Badge tone="slate">{viewing.employee_id}</Badge>
                </div>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              {[
                ['Work email', viewing.user_email],
                ['Phone', viewing.user_phone || '—'],
                ['Role', titleCase(viewing.user_role)],
                ['Reporting to', viewing.manager_name || '—'],
                ['Employment type', titleCase(viewing.employment_type)],
                ['Joining date', formatDate(viewing.date_of_joining)],
                ['Date of birth', formatDate(viewing.date_of_birth)],
                ['Work location', viewing.work_location || '—'],
                ['Base salary', currency(viewing.base_salary)],
                ['Tenure', `${viewing.tenure_years ?? 0} years`],
                ['Bank', viewing.bank_name || '—'],
                ['IFSC', viewing.ifsc || '—'],
                ['Emergency contact', viewing.emergency_contact_name || '—'],
                ['Emergency phone', viewing.emergency_contact_phone || '—'],
              ].map(([label, value]) => (
                <div key={label} className={classNames('rounded-xl bg-slate-50 px-4 py-3')}>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="text-sm text-slate-800 mt-0.5 break-words">{value ?? '—'}</p>
                </div>
              ))}
            </div>

            {viewing.notes && (
              <div className="rounded-xl bg-slate-50 px-4 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Notes</p>
                <p className="text-sm text-slate-700 mt-1 whitespace-pre-line">{viewing.notes}</p>
              </div>
            )}
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={confirmDelete}
        loading={deleteLoading}
        title="Remove employee"
        message={
          deleting
            ? `This will permanently delete ${deleting.full_name} (${deleting.employee_id}) and their login account. This cannot be undone.`
            : ''
        }
        confirmLabel="Delete employee"
      />
    </div>
  )
}
