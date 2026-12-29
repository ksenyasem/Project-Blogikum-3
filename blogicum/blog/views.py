from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now

from core.constants import POSTS_BY_PAGE
from .forms import CommentForm, PostForm, RegistrationForm, UserEditForm
from .models import Category, Comment, Post

User = get_user_model()


def posts_with_comment_count(posts):
    return posts.select_related(
        'author', 'category', 'location'
    ).annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')


def filtered_select_posts(posts):
    return posts_with_comment_count(posts).filter(
        is_published=True,
        pub_date__lte=now(),
        category__is_published=True,
    )


def page_context(request, posts, **extra):
    page_obj = Paginator(posts, POSTS_BY_PAGE).get_page(
        request.GET.get('page')
    )
    return {'page_obj': page_obj, **extra}


def index(request):
    posts = filtered_select_posts(Post.objects)
    return render(
        request, 'blog/index.html', page_context(request, posts)
    )


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    posts = filtered_select_posts(Post.objects.filter(category=category))
    return render(
        request,
        'blog/category.html',
        page_context(request, posts, category=category),
    )


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    is_owner = (
        request.user.is_authenticated
        and request.user.pk == profile_user.pk
    )
    if is_owner:
        posts = posts_with_comment_count(
            Post.objects.filter(author=profile_user)
        )
    else:
        posts = filtered_select_posts(
            Post.objects.filter(author=profile_user)
        )
    return render(
        request,
        'blog/profile.html',
        page_context(request, posts, profile=profile_user),
    )


def post_is_public(post):
    return (
        post.is_published
        and post.pub_date <= now()
        and post.category is not None
        and post.category.is_published
    )


def user_can_view_post(request, post):
    return post_is_public(post) or (
        request.user.is_authenticated
        and post.author_id == request.user.pk
    )


def comment_context(post, form=None):
    context = {
        'post': post,
        'comments': post.comments.select_related('author').order_by(
            'created_at'
        ),
    }
    if form is not None:
        context['form'] = form
    return context


def post_detail(request, post_id):
    post = get_object_or_404(
        posts_with_comment_count(Post.objects), pk=post_id
    )
    if not user_can_view_post(request, post):
        raise Http404
    form = CommentForm() if request.user.is_authenticated else None
    return render(
        request,
        'blog/detail.html',
        comment_context(post, form=form),
    )


@login_required
def create_post(request):
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect(
                'blog:profile', username=request.user.username
            )
    else:
        form = PostForm()
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post.pk)
    else:
        form = PostForm(instance=post)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:index')
    form = PostForm(instance=post)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if not user_can_view_post(request, post):
        raise Http404
    if request.method != 'POST':
        return redirect('blog:post_detail', post_id=post.pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        return redirect('blog:post_detail', post_id=post.pk)
    post = get_object_or_404(
        posts_with_comment_count(Post.objects), pk=post_id
    )
    return render(
        request, 'blog/detail.html', comment_context(post, form=form)
    )


@login_required
def edit_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        form = CommentForm(request.POST, instance=comment)
        if form.is_valid():
            form.save()
            return redirect('blog:post_detail', post_id=post_id)
    else:
        form = CommentForm(instance=comment)
    return render(
        request, 'blog/comment.html', {'comment': comment, 'form': form}
    )


@login_required
def delete_comment(request, post_id, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})


@login_required
def edit_profile(request):
    if request.method == 'POST':
        form = UserEditForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect(
                'blog:profile', username=request.user.username
            )
    else:
        form = UserEditForm(instance=request.user)
    return render(request, 'blog/user.html', {'form': form})


def register(request):
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('login')
    else:
        form = RegistrationForm()
    return render(
        request, 'registration/registration_form.html', {'form': form}
    )
