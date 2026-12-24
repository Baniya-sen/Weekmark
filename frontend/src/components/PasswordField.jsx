export default function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete,
  minLength,
  show,
}) {
  return (
    <label htmlFor={id}>
      {label}
      <input
        id={id}
        name={id}
        type={show ? "text" : "password"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        required
        minLength={minLength}
        maxLength={128}
      />
    </label>
  );
}
