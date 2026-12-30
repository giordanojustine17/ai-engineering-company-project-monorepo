'use client';

import { useState, type FormEvent } from 'react';
import {
  createIncident,
  INCIDENT_BRANCHES,
  INCIDENT_CATEGORIES,
  INCIDENT_ORIGINS,
  INCIDENT_STATUSES,
  IncidentApiError,
  type IncidentCreatePayload,
  type IncidentFieldErrors,
  type IncidentOrigin,
} from '../../../../lib/incidents';
import { ProtectedPage } from '../../../ProtectedPage';

interface IncidentFormValues {
  title: string;
  description: string;
  category: string;
  status: string;
  origin: string;
  branch: string;
}

const INITIAL_VALUES: IncidentFormValues = {
  title: '',
  description: '',
  category: '',
  status: 'open',
  origin: '',
  branch: '',
};

function IncidentRegistrationForm() {
  const [values, setValues] = useState<IncidentFormValues>(INITIAL_VALUES);
  const [fieldErrors, setFieldErrors] = useState<IncidentFieldErrors>({});
  const [formError, setFormError] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [submitting, setSubmitting] = useState(false);

  function updateField(field: keyof IncidentFormValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }));
    setFieldErrors((current) => ({ ...current, [field]: undefined }));
    setFormError('');
    setConfirmation('');
  }

  function validate(): IncidentFieldErrors {
    const errors: IncidentFieldErrors = {};
    if (!values.title.trim()) errors.title = 'Title is required.';
    if (!values.description.trim()) errors.description = 'Description is required.';
    if (!INCIDENT_CATEGORIES.some((option) => option.value === values.category)) errors.category = 'Category is required. Select a category.';
    if (!INCIDENT_STATUSES.some((option) => option.value === values.status)) errors.status = 'Status is required. Select a status.';
    if (!INCIDENT_ORIGINS.some((option) => option.value === values.origin)) errors.origin = 'Origin is required. Select an origin.';
    if (!INCIDENT_BRANCHES.some((option) => option.value === values.branch)) errors.branch = 'Branch is required. Select a branch.';
    return errors;
  }

  async function submitIncident(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');
    setConfirmation('');

    const errors = validate();
    setFieldErrors(errors);
    if (Object.keys(errors).length) return;

    const payload: IncidentCreatePayload = {
      title: values.title.trim(),
      description: values.description.trim(),
      category: values.category as IncidentCreatePayload['category'],
      status: values.status as IncidentCreatePayload['status'],
      origin: values.origin as IncidentOrigin,
      branch: values.branch as IncidentCreatePayload['branch'],
    };

    setSubmitting(true);
    try {
      await createIncident(payload);
      setValues(INITIAL_VALUES);
      setFieldErrors({});
      setConfirmation('Incident registered successfully.');
    } catch (error: unknown) {
      if (error instanceof IncidentApiError) {
        setFieldErrors(error.fieldErrors);
        setFormError(Object.keys(error.fieldErrors).length ? '' : error.message);
      } else {
        setFormError('Unable to register the incident. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  function errorProps(field: keyof IncidentFormValues) {
    const error = fieldErrors[field as keyof IncidentFieldErrors];
    return {
      'aria-invalid': Boolean(error),
      'aria-describedby': error ? `${field}-error` : undefined,
    };
  }

  return (
    <main className="main-content inventory-content">
      <header className="topbar">
        <span>Incidents <span className="breadcrumb-separator">/</span> Register incident</span>
        <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
      </header>
      <div className="page-wrap">
        <section className="page-heading">
          <div>
            <div className="eyebrow">OPERATIONS · INCIDENTS</div>
            <h1>Register incident</h1>
            <p>Record an incident reported by a customer, branch, or internal team.</p>
          </div>
        </section>

        {confirmation && <div className="notice" role="status"><span className="notice-check">✓</span>{confirmation}</div>}

        <section className="panel registration-panel" aria-labelledby="incident-heading">
          <div className="panel-heading">
            <div>
              <h2 id="incident-heading">Incident details</h2>
              <p>All fields are required. The incident ID and timestamps are assigned automatically.</p>
            </div>
          </div>

          <form onSubmit={(event) => { void submitIncident(event); }} noValidate>
            <div className="form-grid incident-form-grid">
              <label className="form-field incident-wide-field" htmlFor="incident-title">
                <span>Title <b>*</b></span>
                <input id="incident-title" name="title" required maxLength={120} value={values.title}
                  onChange={(event) => updateField('title', event.target.value)} placeholder="Briefly describe the incident" {...errorProps('title')} />
                {fieldErrors.title && <small className="incident-field-error" id="title-error">{fieldErrors.title}</small>}
              </label>

              <label className="form-field incident-wide-field" htmlFor="incident-description">
                <span>Description <b>*</b></span>
                <textarea id="incident-description" name="description" required rows={4} value={values.description}
                  onChange={(event) => updateField('description', event.target.value)} placeholder="Provide the relevant details" {...errorProps('description')} />
                {fieldErrors.description && <small className="incident-field-error" id="description-error">{fieldErrors.description}</small>}
              </label>

              <label className="form-field" htmlFor="incident-category">
                <span>Category <b>*</b></span>
                <select id="incident-category" name="category" required value={values.category}
                  onChange={(event) => updateField('category', event.target.value)} {...errorProps('category')}>
                  <option value="">Select a category</option>
                  {INCIDENT_CATEGORIES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                </select>
                {fieldErrors.category && <small className="incident-field-error" id="category-error">{fieldErrors.category}</small>}
              </label>

              <label className="form-field" htmlFor="incident-status">
                <span>Status <b>*</b></span>
                <select id="incident-status" name="status" required value={values.status}
                  onChange={(event) => updateField('status', event.target.value)} {...errorProps('status')}>
                  {INCIDENT_STATUSES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                </select>
                {fieldErrors.status && <small className="incident-field-error" id="status-error">{fieldErrors.status}</small>}
              </label>

              <label className="form-field" htmlFor="incident-origin">
                <span>Origin <b>*</b></span>
                <select id="incident-origin" name="origin" required value={values.origin}
                  onChange={(event) => updateField('origin', event.target.value)} {...errorProps('origin')}>
                  <option value="">Select an origin</option>
                  {INCIDENT_ORIGINS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                </select>
                {fieldErrors.origin && <small className="incident-field-error" id="origin-error">{fieldErrors.origin}</small>}
              </label>

              <label className={`form-field incident-branch-field${values.origin === 'branch' ? ' branch-origin-highlight' : ''}`} htmlFor="incident-branch">
                <span>Branch <b>*</b></span>
                <select id="incident-branch" name="branch" required value={values.branch}
                  onChange={(event) => updateField('branch', event.target.value)} {...errorProps('branch')}>
                  <option value="">Select a branch</option>
                  {INCIDENT_BRANCHES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                </select>
                <small>{values.origin === 'branch' ? 'Select the location reporting this incident.' : 'Branch is required for every incident. Use Central when there is no specific location.'}</small>
                {fieldErrors.branch && <small className="incident-field-error" id="branch-error">{fieldErrors.branch}</small>}
              </label>
            </div>

            {formError && <div className="form-error" role="alert"><span>!</span>{formError}</div>}

            <div className="form-footer">
              <span>The incident ID and created/updated timestamps are generated by the service.</span>
              <button className="button button-primary" type="submit" disabled={submitting}>
                {submitting ? <><span className="button-spinner" /> Registering…</> : 'Register incident'}
              </button>
            </div>
          </form>
        </section>
        <footer className="page-footer">Brasaland Incident Manager <span>·</span> Internal use only</footer>
      </div>
    </main>
  );
}

export default function IncidentRegistrationPage() {
  return <ProtectedPage><IncidentRegistrationForm /></ProtectedPage>;
}