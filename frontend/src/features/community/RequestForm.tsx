import { useState } from 'react'
import type {
  CommunityRequestDetail,
  CommunityRequestInput,
  InfrastructureTopic,
  RequestKind,
} from '../../api/types'
import { Button, Dialog, ErrorNote, Field, fieldErrors } from '../../components/ui'
import { requestKindLabel, topicLabel } from '../../lib/labels'
import { SectorSelect } from '../SectorSelect'
import { OrganizationSelect, useCommunityAction } from './shared'

export function RequestForm({
  request,
  onClose,
  onSaved,
}: {
  request?: CommunityRequestDetail
  onClose: () => void
  onSaved: (id: string) => void
}) {
  const [form, setForm] = useState({
    kind: request?.kind ?? ('infrastructure' as RequestKind),
    topic: request?.topic ?? ('lighting' as InfrastructureTopic),
    subject: request?.subject ?? '',
    description: request?.description ?? '',
    address: request?.address ?? '',
    contact: request?.contact ?? '',
    sector: request?.sector?.id ?? '',
    organization: request?.community_organization?.id ?? '',
  })
  const set = (changes: Partial<typeof form>) => setForm({ ...form, ...changes })
  const save = useCommunityAction<undefined, CommunityRequestDetail>(
    () => {
      const body: CommunityRequestInput = {
        kind: form.kind,
        topic: form.kind === 'infrastructure' ? form.topic : null,
        subject: form.subject,
        description: form.description,
        address: form.address || null,
        contact: form.contact || null,
        sector_id: form.sector || null,
        community_organization_id: form.organization || null,
      }
      return request
        ? {
            path: `requests/${request.id}`,
            method: 'PUT',
            body: { ...body, version: request.version },
          }
        : { path: 'requests', body }
    },
    request ? 'Solicitud actualizada' : 'Solicitud registrada',
  )
  const errors = fieldErrors(save.error)
  return (
    <Dialog
      title={request ? `Editar ${request.code}` : 'Registrar solicitud'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="request-form" variant="primary" busy={save.isPending}>
            {request ? 'Guardar cambios' : 'Registrar solicitud'}
          </Button>
        </>
      }
    >
      <form
        id="request-form"
        className="grid grid-cols-2 gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: (saved) => onSaved(saved.id) })
        }}
      >
        <Field label="Tipo">
          <select
            className="field"
            value={form.kind}
            onChange={(event) => set({ kind: event.target.value as RequestKind })}
          >
            {Object.entries(requestKindLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        {form.kind === 'infrastructure' && (
          <Field label="Tema">
            <select
              className="field"
              value={form.topic}
              onChange={(event) => set({ topic: event.target.value as InfrastructureTopic })}
            >
              {Object.entries(topicLabel).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        )}
        <div className="col-span-2">
          <Field label="Asunto" error={errors.subject}>
            <input
              className="field"
              required
              maxLength={160}
              value={form.subject}
              onChange={(event) => set({ subject: event.target.value })}
            />
          </Field>
        </div>
        <div className="col-span-2">
          <Field label="Descripción" error={errors.description}>
            <textarea
              className="field"
              required
              rows={4}
              maxLength={4000}
              value={form.description}
              onChange={(event) => set({ description: event.target.value })}
            />
          </Field>
        </div>
        <Field label="Dirección" error={errors.address}>
          <input
            className="field"
            maxLength={160}
            value={form.address}
            onChange={(event) => set({ address: event.target.value })}
          />
        </Field>
        <Field label="Sector">
          <SectorSelect value={form.sector} onChange={(sector) => set({ sector })} />
        </Field>
        <Field label="Organización que la presenta">
          <OrganizationSelect
            value={form.organization}
            onChange={(organization) => set({ organization })}
          />
        </Field>
        <Field label="Contacto" hint="Opcional. Solo para responder." error={errors.contact}>
          <input
            className="field"
            maxLength={160}
            value={form.contact}
            onChange={(event) => set({ contact: event.target.value })}
          />
        </Field>
        <div className="col-span-2">
          <ErrorNote error={save.error} />
        </div>
      </form>
    </Dialog>
  )
}
