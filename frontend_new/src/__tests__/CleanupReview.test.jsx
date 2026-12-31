import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { CleanupReview } from '../components/CleanupReview';

afterEach(cleanup);

const file = (path) => ({ path, size: '1.00 MB' });

function open(type, items, extra = {}) {
  const onConfirm = vi.fn();
  render(
    <CleanupReview type={type} items={items} total={items.length} busy={false} onCancel={() => {}} onConfirm={onConfirm} {...extra} />
  );
  return { onConfirm, confirm: screen.getByRole('button', { name: /move to recycle bin/i }) };
}

describe('CleanupReview', () => {
  it('starts with nothing selected for personal files', () => {
    const { onConfirm, confirm } = open('cold', [file('C:\\Users\\me\\photo.jpg')]);
    expect(confirm.disabled).toBe(true);
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledWith(['C:\\Users\\me\\photo.jpg']);
  });

  it('preselects junk but lets the user keep a file', () => {
    const { onConfirm, confirm } = open('junk', [file('a.tmp'), file('b.tmp')]);
    fireEvent.click(screen.getByLabelText(/a\.tmp/));
    fireEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledWith(['b.tmp']);
  });

  it('never lets the last copy of a duplicate be selected', () => {
    open('duplicates', [
      { files: ['one.mp4', 'two.mp4'], size: '5 MB' },
      { files: ['x.zip', 'y.zip'], size: '1 MB' },
    ]);
    fireEvent.click(screen.getByLabelText(/one\.mp4/));
    expect(screen.getByLabelText(/two\.mp4/).disabled).toBe(true);
    expect(screen.getByLabelText(/x\.zip/).disabled).toBe(false);
  });

  it('says when the list is incomplete', () => {
    open('junk', [file('a.tmp')], { total: 1200 });
    expect(screen.getByText(/showing the 1 largest of 1,200/i)).toBeTruthy();
  });
});
