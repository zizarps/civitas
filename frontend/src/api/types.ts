import type { components } from './schema'

type Schemas = components['schemas']

export type Me = Schemas['Me']
export type Meta = Schemas['Meta']
export type Priority = Schemas['Priority']
export type IncidentStatus = Schemas['IncidentStatus']
export type IncidentSource = Schemas['IncidentSource']
export type IncidentItem = Schemas['IncidentListItem']
export type IncidentDetail = Schemas['IncidentDetail']
export type IncidentCreate = Schemas['IncidentCreate']
export type Assignment = Schemas['AssignmentOut']
export type AssignmentStatus = Schemas['AssignmentStatus']
export type Candidate = Schemas['Candidate']
export type Category = Schemas['CategoryOut']
export type Resource = Schemas['ResourceListItem']
export type ResourceStatus = Schemas['ResourceStatus']
export type ResourceKind = Schemas['ResourceKind']
export type ResourceLog = Schemas['LogOut']
export type LogKind = Schemas['LogKind']
export type Shift = Schemas['ShiftOut']
export type ShiftInput = Schemas['ShiftInput']
export type Staff = Schemas['StaffOut']
export type Overview = Schemas['Overview']
export type Activity = Schemas['Activity']
export type Summary = Schemas['Summary']
export type Totals = Schemas['Totals']
export type FeatureCollection = Schemas['FeatureCollection']
export type Feature = Schemas['Feature']
export type SectorSaved = Schemas['SectorSaved']
export type PlaceKind = Schemas['PlaceKind']
export type SearchResult = Schemas['SearchResult']
export type Inbox = Schemas['Inbox']
export type NotificationKind = Schemas['NotificationKind']
export type NotificationPreferences = Schemas['PreferencesOut']
export type CommunityRequest = Schemas['RequestOut']
export type CommunityRequestDetail = Schemas['RequestDetail']
export type CommunityRequestInput = Schemas['RequestInput']
export type CommunityOrganization = Schemas['CommunityOrganizationOut']
export type CommunityOrganizationInput = Schemas['CommunityOrganizationInput']
export type CommunitySummary = Schemas['CommunitySummary']
export type Department = Schemas['DepartmentOut']
export type InfrastructureTopic = Schemas['InfrastructureTopic']
export type RequestKind = Schemas['RequestKind']
export type RequestStatus = Schemas['RequestStatus']
export type RecurringProblem = Schemas['RecurringProblem']
export type Meeting = Schemas['MeetingOut']
export type MeetingInput = Schemas['MeetingInput']
export type Commitment = Schemas['CommitmentOut']
export type User = Schemas['UserOut']
export type Role = Schemas['RoleOut']
export type Session = Schemas['SessionOut']
export type Audit = Schemas['AuditOut']
export type Organization = Schemas['OrganizationOut']
export type OrganizationSummary = Schemas['OrganizationSummary']
export type Timezone = NonNullable<Schemas['OrganizationCreate']['timezone']>

export interface Page<T> {
  items: T[]
  total: number
  page: number
  size: number
}

export type Permission =
  | 'operations.read'
  | 'incidents.read'
  | 'incidents.read_assigned'
  | 'incidents.create'
  | 'incidents.update'
  | 'incidents.close'
  | 'incidents.export'
  | 'dispatch.manage'
  | 'dispatch.respond'
  | 'resources.read'
  | 'resources.log'
  | 'resources.manage'
  | 'shifts.read'
  | 'shifts.manage'
  | 'community.read'
  | 'community.manage'
  | 'analytics.read'
  | 'users.read'
  | 'users.manage'
  | 'territory.manage'
  | 'settings.manage'
  | 'audit.read'
  | 'platform.manage'
