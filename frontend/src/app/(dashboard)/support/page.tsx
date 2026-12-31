'use client';

import { useEffect, useState, useCallback } from 'react';
import toast from 'react-hot-toast';
import { LifeBuoy, Send, Clock, MessageSquare } from 'lucide-react';
import { supportApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input, Textarea } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { formatDateTime, getStatusBadgeClass } from '@/lib/utils';
import type { SupportTicket } from '@/types';

export default function SupportPage() {
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [subject, setSubject] = useState('');
  const [category, setCategory] = useState('general');
  const [priority, setPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [message, setMessage] = useState('');

  const loadTickets = useCallback(async () => {
    setLoading(true);
    try {
      const res = await supportApi.myTickets();
      setTickets(res.data);
    } catch {
      setTickets([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTickets();
  }, [loadTickets]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (subject.trim().length < 3) {
      toast.error('Subject must be at least 3 characters.');
      return;
    }
    if (message.trim().length < 5) {
      toast.error('Please enter a detailed support message.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await supportApi.create({
        subject: subject.trim(),
        category,
        priority,
        message: message.trim(),
      });
      setTickets((prev) => [res.data, ...prev]);
      setSubject('');
      setCategory('general');
      setPriority('medium');
      setMessage('');
      toast.success('Support ticket submitted!');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Failed to submit support ticket.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#F5F7FF]">
          Support Center
        </h1>
        <p className="text-sm text-[#A5AEC4] mt-1.5">
          Submit a support request or track responses from platform administrators.
        </p>
      </div>

      {/* Submit Ticket Form */}
      <Card
        title="Submit a Support Request"
        description="Describe your question, bug report, or feature request."
        headerAction={<LifeBuoy className="h-5 w-5 text-[#00F5FF]" />}
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Subject"
            placeholder="e.g., Unable to export ZIP for multi-page site"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="support-category"
                className="block text-sm font-medium text-[#A5AEC4] mb-1.5"
              >
                Category
              </label>
              <select
                id="support-category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="input-field"
              >
                <option value="general">General Question</option>
                <option value="generation">Website Generation</option>
                <option value="seo_geo">SEO / GEO Analysis</option>
                <option value="account">Account &amp; Access</option>
                <option value="bug">Bug Report</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="support-priority"
                className="block text-sm font-medium text-[#A5AEC4] mb-1.5"
              >
                Priority
              </label>
              <select
                id="support-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as 'low' | 'medium' | 'high')}
                className="input-field"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </div>
          </div>

          <Textarea
            label="Message"
            rows={4}
            placeholder="Provide details, page URLs, or steps to reproduce..."
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            charCount
            maxCount={2000}
          />

          <div className="flex justify-end pt-2">
            <Button
              type="submit"
              variant="primary"
              isLoading={submitting}
              leftIcon={<Send className="h-4 w-4" />}
            >
              Submit Ticket
            </Button>
          </div>
        </form>
      </Card>

      {/* Ticket History */}
      <Card
        title={`Your Tickets (${tickets.length})`}
        description="Real-time status updates and admin notes on your requests."
        headerAction={<MessageSquare className="h-5 w-5 text-[#A855F7]" />}
      >
        {loading ? (
          <div className="space-y-3">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : tickets.length === 0 ? (
          <p className="text-sm text-[#A5AEC4] py-4">
            You haven&apos;t submitted any support tickets yet.
          </p>
        ) : (
          <div className="space-y-3">
            {tickets.map((t) => (
              <div
                key={t.id}
                className="p-4 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-2.5"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <h3 className="font-heading text-sm font-semibold text-[#F5F7FF]">
                    {t.subject}
                  </h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="default" className="capitalize">
                      {t.category.replace(/_/g, ' ')}
                    </Badge>
                    <Badge
                      variant={
                        t.priority === 'high'
                          ? 'danger'
                          : t.priority === 'medium'
                          ? 'warning'
                          : 'info'
                      }
                      className="capitalize"
                    >
                      {t.priority}
                    </Badge>
                    <span
                      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${getStatusBadgeClass(
                        t.status
                      )}`}
                    >
                      {t.status.replace(/_/g, ' ')}
                    </span>
                  </div>
                </div>

                <p className="text-xs text-[#A5AEC4] leading-relaxed">{t.message}</p>

                {t.admin_notes && (
                  <div className="p-3 rounded-lg bg-[#2979FF]/10 border border-[#2979FF]/25 text-xs text-[#F5F7FF]">
                    <span className="font-semibold text-[#00F5FF]">Admin Response: </span>
                    {t.admin_notes}
                  </div>
                )}

                <div className="flex items-center gap-1.5 font-mono text-[11px] text-[#A5AEC4]/70 pt-1">
                  <Clock className="h-3 w-3" />
                  <span>Submitted {formatDateTime(t.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
