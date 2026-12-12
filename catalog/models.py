from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)

    class Meta:
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, related_name='products', on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=220)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    image = models.URLField()
    is_featured = models.BooleanField(default=False)

    def __str__(self):
        return self.name
