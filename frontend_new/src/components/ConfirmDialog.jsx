import React from 'react';
import useSystemStore from '../store/useSystemStore';
import { Button, Modal } from './ui';

export function ConfirmDialog() {
  const question = useSystemStore((state) => state.confirmation);
  if (!question) return null;
  return (
    <Modal
      key={question.title}
      title={question.title}
      onClose={() => question.answer(false)}
      className="w-[min(440px,calc(100vw-48px))]"
      footer={
        <>
          <Button onClick={() => question.answer(false)}>Cancel</Button>
          <Button variant={question.danger ? 'danger' : 'primary'} onClick={() => question.answer(true)}>{question.action}</Button>
        </>
      }
    >
      <p className="text-muted">{question.body}</p>
    </Modal>
  );
}
