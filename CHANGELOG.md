# Changelog

## [3.7.0](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.7...3.7.0) (2026-12-29)


### Features

* **cache:** optional Redis user name ([0882d60](https://github.com/svalbard-watch/swi-metobs-backend/commit/0882d60442778840af9aae7504f90cfad15f13ff))

## [3.6.7](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.6...3.6.7) (2026-12-28)


### Bug Fixes

* **deps:** bump the weekly-deps group with 2 updates ([#102](https://github.com/svalbard-watch/swi-metobs-backend/issues/102)) ([2e824c8](https://github.com/svalbard-watch/swi-metobs-backend/commit/2e824c82b5cef27ce13a16c26ca3a27c1d998d67))

## [3.6.6](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.5...3.6.6) (2026-12-22)


### Bug Fixes

* **deps:** bump googleapis/release-please-action ([#93](https://github.com/svalbard-watch/swi-metobs-backend/issues/93)) ([7634ca7](https://github.com/svalbard-watch/swi-metobs-backend/commit/7634ca7cb080248ab6773aff180c54707812d54b))
* **logging:** read the log level from LOG_LEVEL, INFO by default ([6dbdfd0](https://github.com/svalbard-watch/swi-metobs-backend/commit/6dbdfd03b027a1dbfe466f4f2a7f45008e839057))
* **logging:** read the log level from LOG_LEVEL, INFO by default ([bb95ba5](https://github.com/svalbard-watch/swi-metobs-backend/commit/bb95ba57f7aaaade9ddef6aa4f30c43746fc6971)), refs [#87](https://github.com/svalbard-watch/swi-metobs-backend/issues/87)
* **security:** CORS without credentials, read-only methods ([415c340](https://github.com/svalbard-watch/swi-metobs-backend/commit/415c340e2bb80fe90aceaa2703933618c7cfc05d))
* **security:** CORS without credentials, read-only methods ([4f898a8](https://github.com/svalbard-watch/swi-metobs-backend/commit/4f898a82978682de25cab428dd0013b9d84d5a47)), refs [#97](https://github.com/svalbard-watch/swi-metobs-backend/issues/97)


### Performance Improvements

* **forecast:** format the per-point debug messages only at DEBUG ([cd85dae](https://github.com/svalbard-watch/swi-metobs-backend/commit/cd85daebc79d87ae697ee3ab498218fa6fa02740))

## [3.6.5](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.4...3.6.5) (2026-12-21)


### Bug Fixes

* **docker:** rebuild the image for OS security fixes ([311288f](https://github.com/svalbard-watch/swi-metobs-backend/commit/311288f6f140a9fb165ac03d0f4150aea7e18dc1))
* **docker:** rebuild the image for OS security fixes ([a1698b2](https://github.com/svalbard-watch/swi-metobs-backend/commit/a1698b260163dfb3317003776da0ad9fd3d836ea))

## [3.6.4](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.3...3.6.4) (2026-12-14)


### Bug Fixes

* **deps:** bump the weekly-deps group with 4 updates ([#89](https://github.com/svalbard-watch/swi-metobs-backend/issues/89)) ([25f6699](https://github.com/svalbard-watch/swi-metobs-backend/commit/25f66998fa7e366f358828c4aeb0f04f618eb15b))

## [3.6.3](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.2...3.6.3) (2026-12-09)


### Bug Fixes

* **docker:** rebuild the image for OS security fixes ([4981048](https://github.com/svalbard-watch/swi-metobs-backend/commit/498104893f92aeca2e8e11b4b214562a832dc905))
* **docker:** rebuild the image for OS security fixes ([4e6c2c5](https://github.com/svalbard-watch/swi-metobs-backend/commit/4e6c2c557d43131454d7d105873c447da4c72a05))

## [3.6.2](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.1...3.6.2) (2026-12-07)


### Bug Fixes

* **api:** bound sphere sectors and historical date range ([a25b410](https://github.com/svalbard-watch/swi-metobs-backend/commit/a25b4108e67fd7b744be04c24816902c04d2fdc7))
* **api:** historical 404s, resample and range cap, sphere sectors; raise offline coverage to 95% and gate it ([1812fbd](https://github.com/svalbard-watch/swi-metobs-backend/commit/1812fbd599f1ca4ae08b24d2ee5377db320aa665))

## [3.6.1](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.6.0...3.6.1) (2026-12-07)


### Bug Fixes

* bump docker/login-action from 4.7.0 to 4.8.0 ([e672e15](https://github.com/svalbard-watch/swi-metobs-backend/commit/e672e152da1b8c57d8ad7a86ed2d43de1e188438))
* bump docker/login-action from 4.7.0 to 4.8.0 ([b35bbb9](https://github.com/svalbard-watch/swi-metobs-backend/commit/b35bbb946ea43cfa5366ad55c884d41cb608b31c))

## [3.6.0](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.5.0...3.6.0) (2026-12-07)


### Features

* **cache:** add a pickle-free text codec for small datasets ([ed63ff2](https://github.com/svalbard-watch/swi-metobs-backend/commit/ed63ff29c49c5bb72f3a2cfdfca2b01e81c6ead7))
* **cache:** run blocking handlers off the event loop and retry Redis ([9bf2ddb](https://github.com/svalbard-watch/swi-metobs-backend/commit/9bf2ddbcabee3b9e1a3b306bc62bc4986c5904bb))
* **forecast:** add a per-replica THREDDS lock and read deadlines ([631f8ba](https://github.com/svalbard-watch/swi-metobs-backend/commit/631f8ba82a0c1d4d4ef603bbf7eb2e36649c5b22))
* **forecast:** guard THREDDS reads and share frames through the cache ([4c0175e](https://github.com/svalbard-watch/swi-metobs-backend/commit/4c0175e790492d22e3820b887bc0fc7d18f688b0))
* make sure THREDDS does not block everything ([0de1f6e](https://github.com/svalbard-watch/swi-metobs-backend/commit/0de1f6e92dc72eecc51e75581ab7a32395d5e1b2))


### Bug Fixes

* **forecast:** give opening the THREDDS dataset its own, longer deadline ([0ce1913](https://github.com/svalbard-watch/swi-metobs-backend/commit/0ce1913ab2d996ba6a7cab36fca9cf3a97972a1b))
* **forecast:** keep THREDDS reads off the event loop and answer 503/504 ([c74820f](https://github.com/svalbard-watch/swi-metobs-backend/commit/c74820f3fc3fa53d64c910906f16d27dc6285624))
* refresh uv.lock to latest compatible dependency versions ([a99a53e](https://github.com/svalbard-watch/swi-metobs-backend/commit/a99a53ee2062c9d4d592d4692b6e05c4799fe881))
* update dependencies (supersedes Dependabot PRs) ([c7146b6](https://github.com/svalbard-watch/swi-metobs-backend/commit/c7146b6edcde1e192b90919ee14ac2c726662bfe))

## [3.5.0](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.4.0...3.5.0) (2026-12-06)


### Features

* **forecast:** add a sounding endpoint with derived indicators ([202fbcb](https://github.com/svalbard-watch/swi-metobs-backend/commit/202fbcbded05399084d82efd9e3301cff1948a87))
* **forecast:** add cloud, vertical velocity and turbulence to the profile ([71e90bd](https://github.com/svalbard-watch/swi-metobs-backend/commit/71e90bd66305b2113f1b429baa94faed27069727))
* **forecast:** cache the whole forecast of a grid point in the connector ([7d20844](https://github.com/svalbard-watch/swi-metobs-backend/commit/7d208442221477166e102828f8ec68700b2d3665))
* **forecast:** compute LCL, CCL and convective temperature ([1ef78af](https://github.com/svalbard-watch/swi-metobs-backend/commit/1ef78af631fb7c4f9a4856804094e4d103935d57))
* **forecast:** expose pressure in the point-forecast profile ([2553d23](https://github.com/svalbard-watch/swi-metobs-backend/commit/2553d2359514f187e53ea9a9d9b68ca16458e69f))
* **forecast:** find cloud layers in a profile ([dc32142](https://github.com/svalbard-watch/swi-metobs-backend/commit/dc32142976e0eea56c43fa1f487e2c7aa4b53c98))
* **forecast:** find freezing levels and inversion layers in a profile ([891be4d](https://github.com/svalbard-watch/swi-metobs-backend/commit/891be4d4621168146900ce501335b820e9296526))
* **forecast:** find layers of strong wind shear ([28bb2c2](https://github.com/svalbard-watch/swi-metobs-backend/commit/28bb2c2bdc7608286979dee51b9da7918371d7ec))
* **forecast:** flag supercooled cloud layers where icing can occur ([b8c5842](https://github.com/svalbard-watch/swi-metobs-backend/commit/b8c584222f58c3ee2d367b31c3825c9936fa90ee))
* **forecast:** prefetch the other steps of a sounding point in the background ([9423619](https://github.com/svalbard-watch/swi-metobs-backend/commit/94236192b889f5813f67d1c550dab824d844e810))
* **forecast:** sounding endpoint with derived indicators ([8621c1f](https://github.com/svalbard-watch/swi-metobs-backend/commit/8621c1f42bcb3e0de663cd04dc22b72922cead40))


### Bug Fixes

* bump pandas from 3.1.0 to 3.1.1 in the minor-and-patch group across 1 directory ([8ac59cc](https://github.com/svalbard-watch/swi-metobs-backend/commit/8ac59cc525d42a7650bd25e81dc00bf4acac4ab8))


### Reverts

* **forecast:** drop the whole-forecast cache of a grid point ([547aabb](https://github.com/svalbard-watch/swi-metobs-backend/commit/547aabb5022e9559480beb4cca4b0522ec77523a))

## [3.4.0](https://github.com/svalbard-watch/swi-metobs-backend/compare/3.3.2...3.4.0) (2026-11-07)


### Features

* **github:** add a rate-limit-safe GitHub fetcher ([6cb14be](https://github.com/svalbard-watch/swi-metobs-backend/commit/6cb14be0b59162ee80a891f28f433e70125abdfe))
* **github:** refresh legal and project data at start-up and on a schedule ([6b35e7b](https://github.com/svalbard-watch/swi-metobs-backend/commit/6b35e7b703443d00eb1cfd9789f4bc3c809c9733))
* **legal:** serve released privacy policy and terms of service ([18ced20](https://github.com/svalbard-watch/swi-metobs-backend/commit/18ced201055fd1ef47d589e8d8e618c41ff91d77))
* **legal:** ship neutral placeholder legal documents ([e211bcc](https://github.com/svalbard-watch/swi-metobs-backend/commit/e211bccfe3c234e13b2cbd4ca47e7fa4e670826a))
* **project:** serve contributors, references and release from the backend ([2ab7f77](https://github.com/svalbard-watch/swi-metobs-backend/commit/2ab7f77b5c3750ccd5b5d9f87ebdc06f5d2e54a3))


### Bug Fixes

* bump docker/login-action from 4.6.0 to 4.7.0 ([d06a920](https://github.com/svalbard-watch/swi-metobs-backend/commit/d06a920484b5b5e61ae201a8cbd4933c0ff7c621))
* bump docker/login-action from 4.6.0 to 4.7.0 ([d96e772](https://github.com/svalbard-watch/swi-metobs-backend/commit/d96e7721afedcf0e0b21dedbc9308ec50b75c49f))
* bump the minor-and-patch group across 1 directory with 4 updates ([1fadd68](https://github.com/svalbard-watch/swi-metobs-backend/commit/1fadd68886c703f103e6fcf2ee78027025fc6191))
* bump the minor-and-patch group across 1 directory with 4 updates ([e9bcf0e](https://github.com/svalbard-watch/swi-metobs-backend/commit/e9bcf0e5862222ae81297e92afb5b07d061fa031))
* **project:** use the svalbard-watch org in the default GitHub sources ([4c16a1f](https://github.com/svalbard-watch/swi-metobs-backend/commit/4c16a1fd6fdb276fa0d963a760c274217cf3e0fa))

## [3.3.2](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.3.1...3.3.2) (2026-10-26)


### Bug Fixes

* consolidate dependency updates and fix path-injection alert ([dfbbdc5](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/dfbbdc56217b10a8b08eb5637787b88a305226b3))
* **deps:** consolidate dependency updates ([396dfec](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/396dfecae4d8cbfeccb1b0685ac33cf7e5c21744))
* **security:** select observation data files from a fixed allow-list ([a694dc4](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/a694dc4763c36ee473a7f9146a8e334a904bf280))

## [3.3.1](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.3.0...3.3.1) (2026-10-14)


### Bug Fixes

* **spheres:** expose the Living Ice Project photographer as author ([dc3e2ca](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/dc3e2ca53cd1495480b6ce0fa1cb3962b03e4226))
* **spheres:** expose the Living Ice Project photographer as author ([8662f86](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/8662f86830d7ddf11b7285d3483304635ef02cfa))

## [3.3.0](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.2.2...3.3.0) (2026-10-14)


### Features

* **docker:** run the API as an unprivileged user ([1fae47a](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/1fae47a04f302f0442b6483f67f6e617959d3c67))
* **docker:** run the API as an unprivileged user ([dc00bfa](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/dc00bfafd7e66e77526f4da3f5031d0b1305fdd9))
* **spheres:** add Svalbox photospheres ([648dd80](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/648dd805ef2bc522d1d375faf60ea15b4c6efc56))
* **spheres:** add Svalbox photospheres as a provider ([56da3ee](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/56da3eeea05effb9e27b46a7ecb249117cd62aa3))
* **spheres:** load spheres in the background at startup ([07585e5](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/07585e533474cd523f94cee5be8d5e675a1f24c0))
* **spheres:** optional thumbnail, license and doi fields ([c19ded7](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/c19ded71463030147bca67743532b68981717f91))


### Bug Fixes

* **spheres:** treat a missing thumbnail as none in the LIP parser ([92182e9](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/92182e9a4c10e15ffd4d7d583ad86dbc9759c922))

## [3.2.2](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.2.1...3.2.2) (2026-10-11)


### Bug Fixes

* **deps:** refresh uv.lock to current releases ([23bf69c](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/23bf69c5d352e8adacc7a695965de654547a1ade))

## [3.2.1](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.2.0...3.2.1) (2026-10-11)


### Bug Fixes

* **observations:** return empty timeseries when the cache stores null ([#33](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/issues/33)) ([f8fa786](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/f8fa786c4b6c2188cb429e4abb36730d2e24eb4c))
* update dependencies ([7d853f9](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/7d853f9525ae7bc8f824c193bfaf995f2400c408))

## [3.2.0](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.1.0...3.2.0) (2026-10-04)


### Features

* point forecast time series endpoint ([#31](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/issues/31)) ([1432ef2](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/1432ef2300aa2500d00bae9008ed44e00ab742f5))

## [3.1.0](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.0.6...3.1.0) (2026-10-03)


### Features

* Add AROME-Arctic single-point forecast API with response caching ([479d367](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/479d367f1309ac5efc8e24a429674b872ffc81e2))

## [3.0.6](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.0.5...3.0.6) (2026-08-29)


### Bug Fixes

* publish images as a same-run job instead of a separate tag trigger ([2c53912](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/2c53912bbea0dd966fc8f91a48b716a362ace10f))

## [3.0.5](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/compare/3.0.4...3.0.5) (2026-08-29)


### Bug Fixes

* enable Docker healthcheck against the existing /health route ([037bb35](https://github.com/UNIS-Svalbard-Weather-Information/swi-metobs-backend/commit/037bb35440239924f85bdb567839cbcc13c7a7e5))
