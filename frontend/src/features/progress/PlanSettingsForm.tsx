/**
 * Study-plan editor. Edits the configuration that drives schedule drift:
 * timezone, study weekdays, daily target/new-word pace, plan start and target
 * dates. Saving PUTs to the analytics settings endpoint and, on success,
 * invalidates the analytics queries so the page reflects the new plan.
 *
 * Dates use plain ISO text inputs (YYYY-MM-DD) to keep the form dependency-free
 * and easy to operate by keyboard; invalid input surfaces a field-level error
 * rather than silently dropping the value.
 */
import { useEffect, useState } from 'react';
import {
  Button,
  Checkbox,
  CheckboxGroup,
  Flex,
  NumberField,
  TextField,
  View,
} from '@adobe/react-spectrum';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchPlanSettings,
  updatePlanSettings,
  type StudyPlan,
  type StudyPlanUpdate,
} from '../../api/analytics';
import { ApiError } from '../../api/client';
import { LoadingState } from '../../components/states';

const WEEKDAYS: { value: string; label: string }[] = [
  { value: '1', label: 'Mon' },
  { value: '2', label: 'Tue' },
  { value: '3', label: 'Wed' },
  { value: '4', label: 'Thu' },
  { value: '5', label: 'Fri' },
  { value: '6', label: 'Sat' },
  { value: '7', label: 'Sun' },
];

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

const errorStyle: React.CSSProperties = {
  color: 'var(--spectrum-global-color-red-600, #d31510)',
};

interface FormState {
  timezone: string;
  studyDays: string[];
  dailyTarget: number;
  dailyNewLimit: number;
  startDate: string;
  targetDate: string;
}

function toFormState(plan: StudyPlan): FormState {
  return {
    timezone: plan.timezone,
    // Empty study_days means "every day" — show all selected.
    studyDays:
      plan.study_days && plan.study_days.length > 0
        ? plan.study_days.map(String)
        : WEEKDAYS.map((d) => d.value),
    dailyTarget: plan.daily_target,
    dailyNewLimit: plan.daily_new_limit,
    startDate: plan.start_date ?? '',
    targetDate: plan.target_date ?? '',
  };
}

export function PlanSettingsForm() {
  const queryClient = useQueryClient();
  const settingsQuery = useQuery({
    queryKey: ['analytics', 'plan', 'settings'],
    queryFn: ({ signal }) => fetchPlanSettings(signal),
  });

  const [form, setForm] = useState<FormState | null>(null);
  const [dateError, setDateError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (settingsQuery.data && form === null) {
      setForm(toFormState(settingsQuery.data));
    }
  }, [settingsQuery.data, form]);

  const mutation = useMutation({
    mutationFn: (body: StudyPlanUpdate) => updatePlanSettings(body),
    onSuccess: (updated) => {
      setForm(toFormState(updated));
      setSaved(true);
      void queryClient.invalidateQueries({ queryKey: ['analytics'] });
    },
  });

  if (settingsQuery.isPending || form === null) {
    return <LoadingState label="Loading plan settings" />;
  }

  const update = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    setSaved(false);
  };

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    setDateError(null);

    for (const [label, value] of [
      ['Start date', form.startDate],
      ['Target date', form.targetDate],
    ] as const) {
      if (value && !ISO_DATE.test(value)) {
        setDateError(`${label} must be in YYYY-MM-DD format.`);
        return;
      }
    }

    const allDays = form.studyDays.length === WEEKDAYS.length;
    const body: StudyPlanUpdate = {
      timezone: form.timezone.trim(),
      // Sending [] to the API means "every day"; send that when all are picked.
      study_days: allDays ? [] : form.studyDays.map(Number).sort((a, b) => a - b),
      daily_target: form.dailyTarget,
      daily_new_limit: form.dailyNewLimit,
      plan_start_date: form.startDate || null,
      target_date: form.targetDate || null,
      clear_target_date: form.targetDate === '',
    };
    mutation.mutate(body);
  };

  const apiError =
    mutation.error instanceof ApiError
      ? mutation.error.message
      : mutation.isError
        ? 'Could not save your plan.'
        : null;

  return (
    // A native form with an explicit vertical Flex layout. Spectrum's own
    // <Form> uses a CSS grid whose cells confuse pointer hit-testing for our
    // non-field children (status text, submit button) on narrow viewports;
    // stacking with Flex keeps every control cleanly clickable at any width.
    <form onSubmit={onSubmit} data-testid="plan-settings-form" style={{ maxWidth: '480px' }} noValidate>
      <Flex direction="column" gap="size-200">
        <TextField
          label="Timezone"
          value={form.timezone}
          onChange={(v) => update('timezone', v)}
          description="IANA name, e.g. America/New_York"
          isRequired
          width="100%"
        />
        <CheckboxGroup
          label="Study days"
          value={form.studyDays}
          onChange={(v) => update('studyDays', v)}
        >
          <Flex direction="row" gap="size-200" wrap>
            {WEEKDAYS.map((d) => (
              <Checkbox key={d.value} value={d.value}>
                {d.label}
              </Checkbox>
            ))}
          </Flex>
        </CheckboxGroup>
        <NumberField
          label="Daily target (words/study day)"
          minValue={0}
          maxValue={1000}
          value={form.dailyTarget}
          onChange={(v) => update('dailyTarget', Number.isNaN(v) ? 0 : v)}
          width="100%"
        />
        <NumberField
          label="Daily new-word limit"
          minValue={0}
          maxValue={1000}
          value={form.dailyNewLimit}
          onChange={(v) => update('dailyNewLimit', Number.isNaN(v) ? 0 : v)}
          width="100%"
        />
        <TextField
          label="Plan start date"
          value={form.startDate}
          onChange={(v) => update('startDate', v)}
          description="Format: YYYY-MM-DD"
          width="100%"
        />
        <TextField
          label="Target date (optional)"
          value={form.targetDate}
          onChange={(v) => update('targetDate', v)}
          description="Format: YYYY-MM-DD"
          width="100%"
        />
        <View>
          {dateError ? (
            <span role="alert" data-testid="plan-date-error" style={errorStyle}>
              {dateError}
            </span>
          ) : null}
          {apiError ? (
            <span role="alert" data-testid="plan-save-error" style={errorStyle}>
              {apiError}
            </span>
          ) : null}
          {saved ? (
            <span role="status" data-testid="plan-saved">
              Plan saved.
            </span>
          ) : null}
        </View>
        <View>
          <Button type="submit" variant="primary" isPending={mutation.isPending}>
            Save plan
          </Button>
        </View>
      </Flex>
    </form>
  );
}
