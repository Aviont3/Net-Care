import React, { useState } from 'react';
import { useEscape } from '@/hooks/useEscape';
import type { AccountLink } from '@/services/accountService';

const COPY = {
  invite: { title: 'Portal invite', does: 'set up their parent account', lasts: '14 days' },
  setup: { title: 'Account created', does: 'choose their password', lasts: '3 days' },
  reset: { title: 'Password reset link', does: 'choose a new password', lasts: '30 minutes' },
};

interface Props {
  link: AccountLink;
  name: string;
  onClose: () => void;
}

/** Shows a one-person account link so it can be copied into a text or email. */
export const ShareLinkDialog: React.FC<Props> = ({ link, name, onClose }) => {
  const [copied, setCopied] = useState<'yes' | 'failed' | null>(null);
  const url = window.location.origin + link.path;
  const copy = COPY[link.kind];
  useEscape(true, onClose);

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied('yes');
    } catch {
      setCopied('failed');
    }
  };

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={copy.title}>
      <div className="modal-panel max-w-md p-6">
        <h2 className="text-lg font-semibold text-gray-900">{copy.title}</h2>
        <p className="mt-2 text-sm text-gray-600">
          {link.emailed
            ? `We emailed ${name} a link to ${copy.does}. You can also send it yourself.`
            : `Send this link to ${name} so they can ${copy.does}.`}
        </p>
        <input readOnly value={url} aria-label="Link" onFocus={e => e.target.select()}
          className="mt-4 w-full rounded-lg border border-gray-300 bg-gray-50 px-3 py-2 text-sm text-gray-700" />
        <p className="mt-2 text-sm text-gray-500">
          It works once, for {copy.lasts}. Send it only to {name}: whoever opens it gets into the account.
        </p>
        {copied === 'failed' && <p role="alert" className="mt-2 text-sm text-red-700">Could not copy. Select the link above and copy it.</p>}
        <div className="mt-5 flex gap-3">
          <button type="button" onClick={onClose} className="flex-1 rounded-lg border border-gray-300 px-4 py-2.5 font-medium text-gray-700">Done</button>
          <button type="button" onClick={copyLink} className="flex-1 rounded-lg bg-primary-600 px-4 py-2.5 font-medium text-white hover:bg-primary-700">
            {copied === 'yes' ? 'Copied' : 'Copy link'}
          </button>
        </div>
      </div>
    </div>
  );
};
