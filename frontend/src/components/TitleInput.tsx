import { useState, type ComponentProps } from "react";

type TitleInputProps = Omit<ComponentProps<"input">, "title"> & {
  title: string;
  onSave: (title: string) => Promise<boolean>;
};

export const TitleInput = ({ title, onSave, ...inputProps }: TitleInputProps) => {
  const [draft, setDraft] = useState(title);

  const save = async () => {
    const nextTitle = draft.trim();
    if (!nextTitle || nextTitle === title) {
      setDraft(title);
      return;
    }

    if (!(await onSave(nextTitle))) {
      setDraft(title);
    }
  };

  return (
    <input
      {...inputProps}
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => void save()}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          event.currentTarget.blur();
        }
      }}
    />
  );
};
