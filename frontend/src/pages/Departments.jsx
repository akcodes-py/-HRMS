import { useCallback, useEffect, useMemo, useState } from 'react'
import { departmentApi, designationApi, employeeApi } from '../api/employeeApi'
import { errorMessage } from '../api/axios'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Badge,
  ConfirmDialog,
  EmptyState,
  Field,
  LoadingRows,
  Modal,
  PageHeader,
  ProgressBar,
  Spinner,
} from '../components/ui'
import { currency } from '../lib/format'

export default function Departments() {
  const toast = useToast()
  const [departments, setDepartments] = useState([])
  const [designations, setDesignations] = useState([])
  const [employees, setEmployees] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)

  const [deptOpen, setDeptOpen] = useState(false)
  const [deptForm, setDeptForm] = useState({ name: '', code: '', description: '', head: '' })
  const [editingDept, setEditingDept] = useState(null)

  const [desigOpen, setDesigOpen] = useState(false)
  const [desigForm, setDesigForm] = useState({ title: '', department: '', level: '', min_salary: '', max_salary: '' })
  const [editingDesig, setEditingDesig] = useState(null)

  const [deleting, setDeleting] = useState(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [departmentsData, designationsData, employeesData] = await Promise.all([
        departmentApi.list({ page_size: 100 }),
        designationApi.list({ page_size: 200 }),
        employeeApi.list({ page_size: 200 }),
      ])
      setDepartments(departmentsData)
      setDesignations(designationsData)
      setEmployees(employeesData.results || [])
      if (!selected && departmentsData.length) setSelected(departmentsData[0].id)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load organisation data.'))
    } finally {
      setLoading(false)
    }
  }, [selected])

  useEffect(() => {
    load()
  }, [load])

  const maxHeadcount = useMemo(
    () => Math.max(1, ...departments.map((department) => department.headcount)),
    [departments],
  )

  const visibleDesignations = useMemo(() => {
    if (!selected) return designations
    return designations.filter((designation) => designation.department === selected)
  }, [designations, selected])

  const openCreateDept = () => {
    setEditingDept(null)
    setDeptForm({ name: '', code: '', description: '', head: '' })
    setDeptOpen(true)
  }

  const openEditDept = (department) => {
    setEditingDept(department)
    setDeptForm({
      name: department.name,
      code: department.code,
      description: department.description || '',
      head: department.head || '',
    })
    setDeptOpen(true)
  }

  const submitDept = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = { ...deptForm, head: deptForm.head || null }
      if (editingDept) {
        await departmentApi.update(editingDept.id, payload)
        toast.success('Department updated.')
      } else {
        await departmentApi.create(payload)
        toast.success('Department created.')
      }
      setDeptOpen(false)
      load()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not save the department.'))
    } finally {
      setSaving(false)
    }
  }

  const openCreateDesig = () => {
    setEditingDesig(null)
    setDesigForm({ title: '', department: selected || '', level: '', min_salary: '', max_salary: '' })
    setDesigOpen(true)
  }

  const openEditDesig = (designation) => {
    setEditingDesig(designation)
    setDesigForm({
      title: designation.title,
      department: designation.department,
      level: designation.level || '',
      min_salary: designation.min_salary || '',
      max_salary: designation.max_salary || '',
    })
    setDesigOpen(true)
  }

  const submitDesig = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      if (editingDesig) {
        await designationApi.update(editingDesig.id, desigForm)
        toast.success('Designation updated.')
      } else {
        await designationApi.create(desigForm)
        toast.success('Designation created.')
      }
      setDesigOpen(false)
      load()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not save the designation.'))
    } finally {
      setSaving(false)
    }
  }

  const confirmDelete = async () => {
    setSaving(true)
    try {
      if (deleting.type === 'department') await departmentApi.remove(deleting.id)
      else await designationApi.remove(deleting.id)
      toast.success('Deleted successfully.')
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <PageHeader
        title="Organisation"
        description="Departments, designations and reporting structure."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={openCreateDesig}>
              <Icon name="plus" className="w-4 h-4" /> New designation
            </button>
            <button type="button" className="btn-primary" onClick={openCreateDept}>
              <Icon name="plus" className="w-4 h-4" /> New department
            </button>
          </>
        }
      />

      {error && (
        <div className="mb-4">
          <Alert tone="rose">{error}</Alert>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="xl:col-span-3 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Departments ({departments.length})</h2>
          </div>

          {loading ? (
            <div className="grid sm:grid-cols-2 gap-4">
              {Array.from({ length: 4 }).map((_, index) => (
                <div key={index} className="card p-5 space-y-3">
                  <div className="skeleton h-4 w-1/2" />
                  <div className="skeleton h-3 w-3/4" />
                  <div className="skeleton h-2 w-full" />
                </div>
              ))}
            </div>
          ) : departments.length === 0 ? (
            <div className="card">
              <EmptyState icon="building" title="No departments" description="Create your first department to organise the team." action={<button type="button" className="btn-primary" onClick={openCreateDept}>New department</button>} />
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 gap-4">
              {departments.map((department) => (
                <div
                  key={department.id}
                  className={`card p-5 transition-all cursor-pointer ${
                    selected === department.id ? 'ring-2 ring-indigo-500/60 border-indigo-200' : 'hover:border-slate-300'
                  }`}
                  onClick={() => setSelected(department.id)}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900">{department.name}</p>
                      <p className="text-[11px] font-medium text-slate-400 uppercase tracking-wide">{department.code}</p>
                    </div>
                    <Badge tone="indigo">{department.headcount} people</Badge>
                  </div>
                  <p className="text-xs text-slate-500 mt-2 line-clamp-2 min-h-[32px]">
                    {department.description || 'No description'}
                  </p>
                  <div className="mt-3">
                    <ProgressBar value={(department.headcount / maxHeadcount) * 100} />
                  </div>
                  <div className="flex items-center justify-between mt-3">
                    <p className="text-[11px] text-slate-500">
                      Head: <span className="font-medium text-slate-700">{department.head_name || 'Unassigned'}</span>
                    </p>
                    <div className="flex gap-1">
                      <button
                        type="button"
                        className="btn-ghost btn-sm"
                        onClick={(event) => { event.stopPropagation(); openEditDept(department) }}
                      >
                        <Icon name="edit" className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        className="btn-ghost btn-sm text-rose-600 hover:bg-rose-50"
                        onClick={(event) => { event.stopPropagation(); setDeleting({ type: 'department', id: department.id, name: department.name }) }}
                      >
                        <Icon name="trash" className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="xl:col-span-2">
          <div className="card overflow-hidden">
            <div className="card-header">
              <p className="card-title">
                Designations
                {selected && (
                  <span className="text-slate-400 font-normal">
                    {' '}· {departments.find((department) => department.id === selected)?.name}
                  </span>
                )}
              </p>
              <button type="button" className="btn-secondary btn-sm" onClick={openCreateDesig}>
                <Icon name="plus" className="w-3.5 h-3.5" /> Add
              </button>
            </div>

            {loading ? (
              <LoadingRows rows={5} cols={3} />
            ) : visibleDesignations.length === 0 ? (
              <EmptyState icon="briefcase" title="No designations" description="Add job titles for this department." />
            ) : (
              <div className="divide-y divide-slate-100 max-h-[560px] overflow-y-auto">
                {visibleDesignations.map((designation) => (
                  <div key={designation.id} className="px-5 py-3.5 hover:bg-slate-50/60">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-medium text-slate-800 text-sm truncate">{designation.title}</p>
                        <p className="text-[11px] text-slate-500">
                          {designation.level || 'Any level'} · {designation.employee_count} employees
                        </p>
                        {(Number(designation.min_salary) > 0 || Number(designation.max_salary) > 0) && (
                          <p className="text-[11px] text-slate-400 mt-0.5">
                            {currency(designation.min_salary)} – {currency(designation.max_salary)}
                          </p>
                        )}
                      </div>
                      <div className="flex gap-0.5 shrink-0">
                        <button type="button" className="btn-ghost btn-sm" onClick={() => openEditDesig(designation)}>
                          <Icon name="edit" className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          className="btn-ghost btn-sm text-rose-600 hover:bg-rose-50"
                          onClick={() => setDeleting({ type: 'designation', id: designation.id, name: designation.title })}
                        >
                          <Icon name="trash" className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <Modal
        open={deptOpen}
        onClose={() => setDeptOpen(false)}
        title={editingDept ? 'Edit department' : 'New department'}
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setDeptOpen(false)}>Cancel</button>
            <button type="submit" form="dept-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Save
            </button>
          </>
        }
      >
        <form id="dept-form" onSubmit={submitDept} className="space-y-4">
          <Field label="Name" required>
            <input className="input" required value={deptForm.name} onChange={(event) => setDeptForm({ ...deptForm, name: event.target.value })} />
          </Field>
          <Field label="Code" required>
            <input className="input uppercase" required maxLength={20} value={deptForm.code} onChange={(event) => setDeptForm({ ...deptForm, code: event.target.value.toUpperCase() })} />
          </Field>
          <Field label="Description">
            <textarea className="input min-h-[80px]" value={deptForm.description} onChange={(event) => setDeptForm({ ...deptForm, description: event.target.value })} />
          </Field>
          <Field label="Department head">
            <select className="select" value={deptForm.head} onChange={(event) => setDeptForm({ ...deptForm, head: event.target.value })}>
              <option value="">Unassigned</option>
              {employees.map((employee) => (
                <option key={employee.id} value={employee.id}>{employee.full_name} ({employee.employee_id})</option>
              ))}
            </select>
          </Field>
        </form>
      </Modal>

      <Modal
        open={desigOpen}
        onClose={() => setDesigOpen(false)}
        title={editingDesig ? 'Edit designation' : 'New designation'}
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setDesigOpen(false)}>Cancel</button>
            <button type="submit" form="desig-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Save
            </button>
          </>
        }
      >
        <form id="desig-form" onSubmit={submitDesig} className="space-y-4">
          <Field label="Title" required>
            <input className="input" required value={desigForm.title} onChange={(event) => setDesigForm({ ...desigForm, title: event.target.value })} />
          </Field>
          <Field label="Department" required>
            <select className="select" required value={desigForm.department} onChange={(event) => setDesigForm({ ...desigForm, department: event.target.value })}>
              <option value="">Select department</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>{department.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Level">
            <input className="input" value={desigForm.level} onChange={(event) => setDesigForm({ ...desigForm, level: event.target.value })} placeholder="Junior / Mid / Senior" />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Min salary">
              <input type="number" min="0" className="input" value={desigForm.min_salary} onChange={(event) => setDesigForm({ ...desigForm, min_salary: event.target.value })} />
            </Field>
            <Field label="Max salary">
              <input type="number" min="0" className="input" value={desigForm.max_salary} onChange={(event) => setDesigForm({ ...desigForm, max_salary: event.target.value })} />
            </Field>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={confirmDelete}
        loading={saving}
        title={`Delete ${deleting?.type || ''}`}
        message={`Are you sure you want to delete "${deleting?.name}"? Employees linked to it will become unassigned.`}
        confirmLabel="Delete"
      />
    </div>
  )
}
