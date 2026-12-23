---
version: pypi:django
checked: 6.1.4
news: https://docs.djangoproject.com/en/stable/releases/
---
# Django

## Check with
Tests, `manage.py makemigrations --check --dry-run`, and `manage.py check --deploy` with the production settings. `assertNumQueries` on every list page.

## Avoid, and do this instead
- **A loop that touches a relation.** One query per row. `select_related` for one object, `prefetch_related` for many. Prove it with `assertNumQueries`.
- **`Order.objects.get(pk=pk)` in a view.** Anyone can open any order. Start from the user: `get_object_or_404(request.user.orders, pk=pk)`.
- **`x.count += 1; x.save()`.** Two people at once and one is lost. Use `F("count") + 1`, or `select_for_update()` inside `atomic()`.
- **Mail, tasks or webhooks inside a transaction.** They go out even if it rolls back. Use `transaction.on_commit()`.
- **`fields = "__all__"` in forms and serializers.** A new column becomes editable by itself. List the fields.
- **Checking "does it exist" before creating.** Add a `UniqueConstraint` and handle the `IntegrityError`.
- **`default=timezone.now()` or `default=[]`.** Pass the function: `timezone.now`, `list`.
- **`null=True` on text fields.** Two ways to be empty. Use `blank=True, default=""`, except with `unique=True`.
- **`mark_safe()` or `|safe` with user text.** Use `format_html()`.
- **SQL with f-strings** in `raw()`, `extra()` or `execute()`. Pass `params`.
- **Importing `User`.** Use `settings.AUTH_USER_MODEL` in models and `get_user_model()` elsewhere.
- **Signals for your own code.** Call a function. Bulk operations and `update()` skip them.
- **`@csrf_exempt` to make a request work.** Send the token.
- **Pages without `order_by()`.** Rows repeat or go missing.

## Migrations
- In data migrations, use `apps.get_model()`, never the real model. Give a reverse. Keep them apart from schema changes.
- On a live table: add the column as nullable, fill it in batches, then tighten. Remove a column one release after the code stops using it.
- On PostgreSQL, big indexes with `AddIndexConcurrently` and `atomic = False`.

## Before 5.2
- No longer gets security fixes. Tell the user once. 5.2 is the long-term version.

## From 5.0
- `db_default` for defaults the database sets, `GeneratedField` for columns it calculates.

## From 5.1
- `LoginRequiredMiddleware` closes every view by default. Open one with `@login_not_required`. In a new project, start with it.

## Before 6.0
- No built-in tasks or content security policy. Use what the project has.

## From 6.0
- `django.tasks` is built in, but the two included backends are for development. Production needs a backend with a worker. Arguments must survive JSON: send ids, not objects.
- `SECURE_CSP` and its middleware replace `django-csp`.

## From 6.1
- `Book.objects.fetch_mode(models.FETCH_PEERS)` turns 11 queries into 2 for foreign keys, one-to-one and deferred fields. It does nothing for `book_set` and many-to-many: those still need `prefetch_related`.
- `FETCH_RAISE` in hot paths and tests makes a forgotten query fail.
- `DB_CASCADE` deletes in the database and does not send delete signals.
- `MAILERS` replaces the `EMAIL_*` settings. In `send_mail`, `using=` replaces `connection` and `fail_silently`.
