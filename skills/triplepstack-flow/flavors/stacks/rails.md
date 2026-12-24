---
version: gem:rails
checked: 8.1
news: https://rubyonrails.org/category/releases
match:
  - Gemfile contains "rails"
  - config/application.rb
---
# Ruby on Rails

Checked against Rails 8.1.

## Check with
The project's own commands first. Otherwise `bin/rails test` or `bundle exec rspec`, `bundle exec rubocop`, and `bin/brakeman` if the project has it.

## Avoid, and do this instead
- **String interpolation in queries** (`where("name = '#{x}'")`). Use hash conditions or placeholders: `where(name: x)`, `where("name = ?", x)`.
- **`params.permit!` or passing `params` straight to `create`/`update`.** Permit only the expected keys.
- **Associations read in a loop** (N+1). Use `includes`/`preload`, and turn on `strict_loading` where it fits.
- **Side effects in `after_save`** (emails, HTTP calls, jobs). The transaction can still roll back. Use `after_commit`, or enqueue a job.
- **`html_safe` / `raw` on anything a user typed.** Let ERB escape it, or `sanitize` it.
- **A migration that locks a big table**: an index without `algorithm: :concurrently` on PostgreSQL, a column with a volatile default, a backfill inside the migration. Add the column, backfill in batches in a job, then add the constraint.
- **`update_attribute` / `update_column`** to get past validations. Fix the data or the validation instead.

## Before 7.1
- `normalizes`, `generates_token_for` and `authenticate_by` do not exist yet: keep the project's callbacks and token code.

## From 7.1
- Use `normalizes :email, with: ->(e) { e.strip.downcase }` instead of a `before_validation` callback, and `User.authenticate_by(email:, password:)` for sign-in: it takes as long whether or not the user exists.

## From 8.0
- Use `params.expect(user: [:name, :email])` instead of `require(...).permit(...)`: a malformed request gets a 400, not a 500.
- New apps come with Solid Queue, Solid Cache, Solid Cable and an authentication generator. Use what the app already has instead of adding Sidekiq or Devise inside a small change.
