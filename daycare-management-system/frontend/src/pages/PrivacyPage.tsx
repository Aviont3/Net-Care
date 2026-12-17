import React from 'react';
import { Link } from 'react-router-dom';
import { LEGAL } from '@/config/legal';
import { Blank, LegalDocument, Section } from '@/components/legal/LegalDocument';

/**
 * Privacy Policy. DRAFT: review with a lawyer before launch.
 * Retention, consent and MFA wording follow src/config/legal.ts, so the open
 * decisions in issue #31 are one-line changes there.
 */
const years = (n: number) => `${n} year${n === 1 ? '' : 's'}`;

const SERVICE_PROVIDERS: { name: string; purpose: string }[] = [
  { name: 'Railway', purpose: 'Hosts the application servers and database.' },
  { name: 'Vercel', purpose: 'Hosts the website and app files.' },
  { name: 'Cloud storage (Cloudflare R2 or Amazon S3)', purpose: 'Stores uploaded photos in a private bucket.' },
  { name: 'SendGrid (Twilio)', purpose: 'Sends account, waitlist, billing and center emails.' },
  { name: 'Stripe', purpose: 'Processes card and bank payments. We never see or store full card numbers.' },
  {
    name: 'OpenAI',
    purpose:
      "Writes optional daily report summaries. Only the child's first name and that day's activity, meal and nap entries are sent; last names are removed. OpenAI does not use API data to train its models.",
  },
];

export const PrivacyPage: React.FC = () => (
  <LegalDocument
    title="Privacy Policy"
    intro={
      <>
        <p>
          {LEGAL.companyName} is software that licensed child care homes and centers use to run their programs. This
          policy explains what information the Service holds, how we protect it and the choices families and
          providers have.
        </p>
        <p className="mt-3">
          <strong>Who is responsible.</strong> Your child care provider decides what information about your family
          is recorded and who can see it. {LEGAL.companyName} stores and processes that information for the provider,
          following the provider's instructions and this policy. Questions about a specific child's records are best
          sent to the provider first; you can always reach us at <Blank value={LEGAL.contactEmail} />.
        </p>
      </>
    }
  >
    <Section id="collect" title="1. Information we hold">
      <ul className="list-disc space-y-2 pl-6">
        <li><strong>Provider and staff accounts:</strong> names, email addresses, phone numbers, roles, and sign-in activity.</li>
        <li><strong>Parents and guardians:</strong> names, contact details, relationship to the child, authorized pickup people, custody or access limits the provider records, and messages with the provider.</li>
        <li>
          <strong>Children:</strong> name, date of birth, enrollment and attendance, daily activities, meals, naps,
          photos, allergies, medications, immunizations, incident reports, school information, and CACFP and licensing
          records.
        </li>
        <li><strong>Billing:</strong> tuition plans, invoices and payment status. Card and bank details are held by Stripe, not by us.</li>
        <li><strong>Technical data:</strong> a record of which account opened which record and when (the access log), IP address and browser type, used for security.</li>
      </ul>
      <p>
        We do not collect biometric identifiers such as fingerprints or face scans, and we do not use facial
        recognition on photos.
      </p>
    </Section>

    <Section id="children" title="2. Children's privacy (COPPA)">
      <p>
        Children do not use {LEGAL.companyName} or have accounts. Information about children is entered by their
        provider and by their parents or guardians, not collected from the children themselves. We treat it as
        sensitive and follow the principles of the Children's Online Privacy Protection Act (COPPA): we collect only
        what the provider needs to care for the child, never use it for advertising or profiling, and let parents
        review and correct it.
      </p>
      {LEGAL.coppaConsent === 'provider_collects' ? (
        <p>
          Your provider collects your consent to record and share information and photos of your child, usually on
          its enrollment forms. You can withdraw that consent at any time by telling your provider.
        </p>
      ) : (
        <p>
          Before photos and daily notes about your child are shared through the parent portal, a parent or guardian
          confirms consent in the portal. You can withdraw that consent in the portal at any time.
        </p>
      )}
    </Section>

    <Section id="use" title="3. How we use information">
      <ul className="list-disc space-y-2 pl-6">
        <li>to provide the Service to your provider and to you through the parent portal;</li>
        <li>to send emails you or your provider asked for (invoices, waitlist updates, center messages and alerts);</li>
        <li>to keep the Service secure, including detecting unusual access, and to fix problems;</li>
        <li>to meet legal obligations.</li>
      </ul>
      <p><strong>We do not sell personal information, share it for advertising, or show ads in the Service.</strong></p>
    </Section>

    <Section id="share" title="4. Who can see it">
      <ul className="list-disc space-y-2 pl-6">
        <li>
          <strong>The provider and its staff</strong>, based on the role the provider gives each account.
        </li>
        <li>
          <strong>Parents and guardians</strong> see only their own children, and only the access level the provider
          has set (for example, a guardian whose access is restricted or revoked by a custody order sees less or
          nothing). Staff entries reach the parent portal after a short delay so mistakes can be fixed.
        </li>
        <li><strong>Service providers</strong> listed below, who process data only on our instructions.</li>
        <li>
          <strong>Authorities</strong> when the law requires it, such as DCFS licensing reviews, CACFP audits, or a
          valid court order. Child care providers are also mandated reporters under Illinois law.
        </li>
      </ul>
      <div className="overflow-hidden rounded-lg border border-gray-200">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-gray-900">
            <tr><th className="px-4 py-2 font-medium">Service provider</th><th className="px-4 py-2 font-medium">What it does</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {SERVICE_PROVIDERS.map(p => (
              <tr key={p.name}><td className="px-4 py-2 align-top font-medium">{p.name}</td><td className="px-4 py-2">{p.purpose}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>

    <Section id="security" title="5. How we protect it">
      <ul className="list-disc space-y-2 pl-6">
        <li>All traffic is encrypted (HTTPS). Passwords are stored hashed, never in plain text.</li>
        <li>Photos are kept in private storage and shown only through links that expire after 15 minutes. Photos shown to parents carry a faint watermark tied to the viewing account.</li>
        <li>Every time an account opens a child's record, it is logged, and the provider can see who opened what. Unusual activity (for example, one account opening many children's records, or sensitive records opened late at night) raises an alert for the director.</li>
        <li>Accounts sign out after {LEGAL.idleSignOutMinutes} minutes of inactivity.{LEGAL.mfa && ' Staff and admin accounts use an extra sign-in check (multi-factor authentication).'}</li>
      </ul>
      <p>
        If a breach affects your personal information, we will tell the provider and affected people without
        unreasonable delay, as required by the Illinois Personal Information Protection Act.
      </p>
    </Section>

    <Section id="retention" title="6. How long we keep it">
      <ul className="list-disc space-y-2 pl-6">
        <li>Records stay while the child is enrolled, and afterwards for as long as the provider must keep them for DCFS licensing and CACFP (CACFP requires the current year plus 3 years).</li>
        <li>Photos of a child are deleted automatically {LEGAL.photoPurgeDays} days after the child's withdrawal date.</li>
        <li>Access logs are kept for {years(LEGAL.accessLogRetentionYears)}, then deleted automatically.</li>
        <li>If a provider cancels, its data is deleted {LEGAL.deleteAfterCancelDays} days after cancellation, apart from backups, which roll off on their normal schedule.</li>
      </ul>
    </Section>

    <Section id="choices" title="7. Your choices and rights">
      <ul className="list-disc space-y-2 pl-6">
        <li><strong>See and correct:</strong> parents can view their children's records in the parent portal and ask the provider to correct anything wrong.</li>
        <li><strong>Download:</strong> providers can download a full export of their data from Settings at any time.</li>
        <li><strong>Delete:</strong> ask your provider, or email us, to delete information that the law doesn't require to be kept.</li>
        <li><strong>Emails:</strong> optional emails (such as alert emails) can be turned off; account, billing and safety emails can't.</li>
      </ul>
      <p>
        To make a request, contact your provider or email <Blank value={LEGAL.contactEmail} />. We will answer within 30 days.
      </p>
    </Section>

    <Section id="cookies" title="8. Cookies and storage on your device">
      <p>
        We use only what is needed to keep you signed in and remember settings. We don't use advertising or
        cross-site tracking cookies. The installable app stores app files on your device so it opens quickly; it does
        not store children's records or photos there.
      </p>
    </Section>

    <Section id="changes" title="9. Changes">
      <p>
        We will post any update here and email providers at least 30 days before a material change. See also our{' '}
        <Link to="/terms" className="text-primary-600 underline">Terms of Service</Link>.
      </p>
    </Section>

    <Section id="contact" title="10. Contact">
      <p>
        <Blank value={LEGAL.companyDescription} />, <Blank value={LEGAL.mailingAddress} />.
        Email: <Blank value={LEGAL.contactEmail} />.
      </p>
    </Section>
  </LegalDocument>
);

export default PrivacyPage;
