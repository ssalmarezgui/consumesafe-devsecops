{{/*
Nom court du chart (tronqué à 63 caractères selon la norme DNS Kubernetes).
*/}}
{{- define "mon-app.name" -}}
{{- default .Chart.Name .Values.global.appName | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Nom complet de la release.
*/}}
{{- define "mon-app.fullname" -}}
{{- if contains (include "mon-app.name" .) .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name (include "mon-app.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{/*
Version formatée du chart.
*/}}
{{- define "mon-app.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Labels standards Kubernetes (recommandations officielles app.kubernetes.io/*).
*/}}
{{- define "mon-app.labels" -}}
helm.sh/chart: {{ include "mon-app.chart" . }}
app.kubernetes.io/name: {{ include "mon-app.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/part-of: {{ .Values.global.partOf }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
environment: {{ .Values.global.environment }}
owner: {{ .Values.global.owner }}
{{- end -}}

{{/*
Labels de sélection par composant (ex. backend ou frontend).
*/}}
{{- define "mon-app.componentSelector" -}}
app.kubernetes.io/name: {{ include "mon-app.name" .root }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/*
Nom du ServiceAccount utilisé par les pods.
*/}}
{{- define "mon-app.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (printf "%s-sa" (include "mon-app.fullname" .)) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{/*
Image complète avec validation stricte contre les tags non définis.
*/}}
{{- define "mon-app.image" -}}
{{- if not .tag -}}
{{- fail "Le tag d'image Docker doit être défini explicitement." -}}
{{- end -}}
{{- printf "%s:%s" .repository .tag -}}
{{- end -}}

{{/*
Règles de répartition des pods sur plusieurs noeuds (haute disponibilité).
*/}}
{{- define "mon-app.topologySpread" -}}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app.kubernetes.io/instance: {{ .root.Release.Name }}
        app.kubernetes.io/component: {{ .component }}
{{- end -}}