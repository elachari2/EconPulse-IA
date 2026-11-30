import React, { useState } from 'react';
import { useForm, Controller } from 'react-hook-form';
import axios from 'axios';
import { toast } from 'react-hot-toast';

/**
 * Form to trigger financial intelligence generation.
 * Sends a POST request to `/api/v1/intelligence/generate` with the selected
 * parameters and displays the resulting job ID.
 */
interface FormValues {
  scope_type: 'company' | 'sector' | 'market';
  symbol?: string;
  sector?: string;
  start_date: string; // ISO date string (yyyy-mm-dd)
  end_date: string;   // ISO date string
}

const GenerateIntelligenceForm: React.FC = () => {
  const { control, handleSubmit, watch, reset } = useForm<FormValues>({
    defaultValues: {
      scope_type: 'company',
      symbol: '',
      sector: '',
      start_date: '',
      end_date: '',
    },
  });
  const [loading, setLoading] = useState(false);

  const onSubmit = async (data: FormValues) => {
    setLoading(true);
    try {
      const payload: any = {
        scope_type: data.scope_type,
        start_date: data.start_date,
        end_date: data.end_date,
      };
      if (data.scope_type === 'company') {
        payload.symbol = data.symbol;
      } else if (data.scope_type === 'sector') {
        payload.sector = data.sector;
      }
      const response = await axios.post('/api/v1/intelligence/generate', payload);
      const jobId = response.data.job_id ?? response.data.id ?? 'unknown';
      toast.success(`Insight generation started – job ID: ${jobId}`);
      reset();
    } catch (err: any) {
      const msg = err?.response?.data?.detail || err.message || 'Unexpected error';
      toast.error(`Failed to start generation: ${msg}`);
    } finally {
      setLoading(false);
    }
  };

  // Show/hide fields based on scope selection
  const scope = watch('scope_type');

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4 p-4 border rounded bg-white">
      <div>
        <label className="block font-medium mb-1" htmlFor="scope_type">
          Scope Type
        </label>
        <Controller
          name="scope_type"
          control={control}
          render={({ field }) => (
            <select {...field} id="scope_type" className="w-full border rounded p-2">
              <option value="company">Company</option>
              <option value="sector">Sector</option>
              <option value="market">Market Overview</option>
            </select>
          )}
        />
      </div>

      {scope === 'company' && (
        <div>
          <label className="block font-medium mb-1" htmlFor="symbol">
            Company Symbol / Ticker
          </label>
          <Controller
            name="symbol"
            control={control}
            rules={{ required: true, minLength: 1 }}
            render={({ field }) => (
              <input {...field} id="symbol" type="text" className="w-full border rounded p-2" placeholder="e.g. AAPL" />
            )}
          />
        </div>
      )}

      {scope === 'sector' && (
        <div>
          <label className="block font-medium mb-1" htmlFor="sector">
            Sector Name
          </label>
          <Controller
            name="sector"
            control={control}
            rules={{ required: true, minLength: 1 }}
            render={({ field }) => (
              <input {...field} id="sector" type="text" className="w-full border rounded p-2" placeholder="e.g. Technology" />
            )}
          />
        </div>
      )}

      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="block font-medium mb-1" htmlFor="start_date">
            Start Date
          </label>
          <Controller
            name="start_date"
            control={control}
            rules={{ required: true }}
            render={({ field }) => (
              <input {...field} id="start_date" type="date" className="w-full border rounded p-2" />
            )}
          />
        </div>
        <div>
          <label className="block font-medium mb-1" htmlFor="end_date">
            End Date
          </label>
          <Controller
            name="end_date"
            control={control}
            rules={{ required: true }}
            render={({ field }) => (
              <input {...field} id="end_date" type="date" className="w-full border rounded p-2" />
            )}
          />
        </div>
      </div>

      <button
        type="submit"
        disabled={loading}
        className="w-full bg-blue-600 text-white font-semibold py-2 px-4 rounded hover:bg-blue-700 disabled:opacity-50"
      >
        {loading ? 'Generating...' : 'Generate Insight'}
      </button>
    </form>
  );
};

export default GenerateIntelligenceForm;
